"""One searchable home for keyboard, mouse and wheel shortcuts."""
import json
from pathlib import Path
import sys
import dbus
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QFrame,QHBoxLayout,QLabel,QLineEdit,QListWidget,QListWidgetItem,
    QPushButton,QSizePolicy,QVBoxLayout,QWidget)
from actions import tr
from notch_shortcuts import ShortcutCard, current as notch_current
from shortcut_capture import ShortcutCapture
import pointer_shortcuts as pointer
import shortcut_catalog as catalog


def label(text, muted=False):
    result=QLabel(text);result.setWordWrap(True);result.setTextFormat(Qt.PlainText)
    result.setProperty('muted',muted);result.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
    return result


class DesktopShortcutCard(QFrame):
    changed = Signal()
    def __init__(self, details):
        super().__init__();self.details=details;self.recorders=[]
        self.setObjectName('settingsCard')
        box=QVBoxLayout(self);box.setContentsMargins(18,16,18,16);box.setSpacing(10)
        title=label(details[3] or details[1]);font=title.font();font.setBold(True);title.setFont(font);box.addWidget(title)
        box.addWidget(label(tr('Global keyboard shortcuts for {app}. Applications can inhibit them, for example while a game is active.').format(app=details[2]),True))
        self.rows=QVBoxLayout();box.addLayout(self.rows)
        buttons=QHBoxLayout();box.addLayout(buttons)
        self.add=QPushButton(tr('Add shortcut'));self.add.setProperty('quiet',True);self.add.clicked.connect(lambda:self.add_row(QKeySequence()));buttons.addWidget(self.add)
        reset=QPushButton(tr('Reset'));reset.setProperty('quiet',True);reset.clicked.connect(self.reset);buttons.addWidget(reset)
        buttons.addStretch()
        save=QPushButton(tr('Save'));save.setProperty('primary',True);save.clicked.connect(self.save);buttons.addWidget(save)
        self.message=label('',True);box.addWidget(self.message)
        try:self.fill(catalog.current(details))
        except dbus.DBusException:self.message.setText(tr('Could not read this shortcut. Try refreshing.'));save.setEnabled(False)

    def add_row(self, sequence):
        frame=QWidget();row=QHBoxLayout(frame);row.setContentsMargins(0,0,0,0)
        recorder=ShortcutCapture(parent=frame);recorder.setBinding(sequence)
        recorder.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed);row.addWidget(recorder,1)
        clear=QPushButton('×');clear.setAccessibleName(tr('Remove this shortcut'));clear.setProperty('quiet',True);clear.setFixedWidth(36)
        clear.clicked.connect(lambda:self.remove_row(frame,recorder));row.addWidget(clear)
        self.rows.addWidget(frame);self.recorders.append(recorder)

    def remove_row(self,frame,recorder):
        recorder.cancel();self.recorders.remove(recorder);frame.hide();frame.deleteLater();self.add.setEnabled(True)

    def fill(self,values):
        for recorder in self.recorders:recorder.cancel()
        self.recorders=[]
        while self.rows.count():self.rows.takeAt(0).widget().deleteLater()
        for value in values or [QKeySequence()]:self.add_row(value)

    def reset(self):
        try:self.fill(catalog.defaults(self.details));self.message.setText(tr('Defaults selected. Save to apply.'))
        except dbus.DBusException:self.message.setText(tr('Could not read the defaults.'))

    def save(self):
        try:catalog.assign(self.details,[r.binding for r in self.recorders if not r.binding.isEmpty()])
        except ValueError as error:self.message.setText(str(error));return
        except dbus.DBusException:self.message.setText(tr('Could not save the shortcut. Refresh to check its current bindings.'));return
        self.message.setText(tr('Shortcuts saved.'));self.changed.emit()

    def hideEvent(self,event):
        for recorder in self.recorders:recorder.cancel()
        super().hideEvent(event)


class ShortcutsPage(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.rows=[];self.loading=False;self.card=None;self.selected_id=None
        self.setProperty('settingsDesigned',True)
        box=QVBoxLayout(self);box.setContentsMargins(0,0,0,0);box.setSpacing(14)
        box.addWidget(label(tr('Find an action, then choose how to open it. Notch and wheel actions can use a keyboard shortcut, a mouse button or modified scrolling.')))
        top=QHBoxLayout();box.addLayout(top)
        self.search=QLineEdit();self.search.setPlaceholderText(tr('Search actions, apps or keys…'));self.search.setAccessibleName(tr('Search shortcuts'))
        self.search.textChanged.connect(self.filter);top.addWidget(self.search,1)
        refresh=QPushButton(tr('Refresh'));refresh.setProperty('quiet',True);refresh.clicked.connect(self.refresh);top.addWidget(refresh)
        self.message=label('',True);box.addWidget(self.message)
        self.list=QListWidget();self.list.setMinimumHeight(280);self.list.setMaximumHeight(360)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);self.list.setWordWrap(True);self.list.setAccessibleName(tr('Shortcut actions'))
        self.list.currentItemChanged.connect(self.select);box.addWidget(self.list,1)
        self.details=QVBoxLayout();box.addLayout(self.details);box.addStretch()
        self.refresh()

    def menu_rows(self):
        from wheel_profiles import profiles
        from wheel_shortcuts import current
        rows=[]
        for key,title in [('radial',tr('Radial menu')),('toggle',tr('Open or close the notch'))]:
            sequence=notch_current(key)
            rows.append({'id':key,'title':title,'app':tr('Notch & Tools'),'kind':'menu','keys':[sequence.toString()], 'name':title})
        for key,profile in profiles(self.owner.settings).items():
            sequence=current(key,profile.name)
            rows.append({'id':key,'title':profile.name,'app':tr('Custom wheels'),'kind':'wheel','keys':[sequence.toString()],'name':profile.name})
        for row in rows:
            binding=pointer.current(row['id'])
            if binding:row['keys'].append(pointer.label(binding))
        return rows

    def refresh(self):
        if self.loading:return
        self.loading=True;self.message.setText(tr('Reading shortcuts…'))
        try:self.rows=self.menu_rows()
        except dbus.DBusException:self.rows=[]
        self.filter()
        def done(output):
            self.loading=False
            try:
                data=json.loads(output)
                if not data.get('ok'):raise ValueError(data.get('problem',''))
                self.rows+=data['actions'];self.message.setText(tr('Select an action below. Changes apply only when you press Save.'));self.filter()
            except (ValueError,KeyError,TypeError):self.message.setText(tr('Could not read desktop shortcuts. Refresh to retry.'))
        def failed(error):
            self.loading=False;self.message.setText(tr('Could not read desktop shortcuts. Refresh to retry.'))
        self.owner.worker([sys.executable,str(Path(__file__).with_name('shortcut_catalog.py'))],done,failed)

    def filter(self):
        previous=self.list.currentItem().data(Qt.UserRole)['id'] if self.list.currentItem() else ''
        query=self.search.text().casefold().replace('super','meta').replace(' ','')
        self.list.blockSignals(True);self.list.clear();selected=None
        for row in self.rows:
            haystack=(' '.join([row['title'],row['app'],*row['keys']])).casefold().replace('super','meta').replace(' ','')
            if query not in haystack:continue
            binding=' · '.join(k.replace('Meta','Super') for k in row['keys'] if k) or tr('Unassigned')
            item=QListWidgetItem(row['title']+'  ·  '+row['app']+'\n'+binding);item.setData(Qt.UserRole,row)
            self.list.addItem(item)
            if row['id']==previous:selected=item
        self.list.blockSignals(False)
        if selected:self.list.setCurrentItem(selected)
        elif self.list.count():self.list.setCurrentRow(0)
        else:self.select(None,None)

    def update_selected(self):
        row=next((r for r in self.rows if r['id']==self.selected_id),None)
        if not row:return
        try:
            if row['kind']=='desktop':row['keys']=[v.toString() for v in catalog.current(row['details'])]
            else:
                sequence=self.card.reader();row['keys']=[sequence.toString()]
                binding=pointer.current(row['id'])
                if binding:row['keys'].append(pointer.label(binding))
            self.filter()
        except dbus.DBusException:self.message.setText(tr('Saved. Refresh to reload the shortcut list.'))

    def select(self,item,previous):
        ident=item.data(Qt.UserRole)['id'] if item else None
        if ident==self.selected_id:return
        self.selected_id=ident
        if self.card:
            self.card.hide();self.details.removeWidget(self.card);self.card.deleteLater();self.card=None
        if not item:return
        row=item.data(Qt.UserRole)
        if row['kind']=='menu':self.card=ShortcutCard(self.owner,row['id'])
        elif row['kind']=='wheel':
            import wheel_shortcuts
            self.card=ShortcutCard(self.owner,row['id'],title=row['title'],
                reader=lambda:wheel_shortcuts.current(row['id'],row['name']),
                writer=lambda value:wheel_shortcuts.assign(row['id'],row['name'],self.owner.helpers,value))
        else:self.card=DesktopShortcutCard(row['details'])
        self.card.changed.connect(self.update_selected)
        self.details.addWidget(self.card)
