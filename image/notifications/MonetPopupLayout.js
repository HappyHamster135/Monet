// SPDX-License-Identifier: GPL-3.0-or-later
// Coordinates are screen-relative, in logical pixels; clamp anew after any
// output/scale/content-size change without rewriting the user's saved choice.
function place(popups, area, horizontal, vertical, spacing) {
    const margin = 8;
    const clamp = (value, low, high) => Math.max(low, Math.min(value, Math.max(low, high)));
    const upwards = vertical >= 0.5;
    let edge = null, filled = 0;
    for (const popup of popups) {
        if (!popup) continue;
        const first = edge === null;
        popup.x = Math.round(clamp(area.x + horizontal * area.width,
            area.x + margin, area.x + area.width - popup.width - margin));
        const desired = first ? area.y + vertical * area.height
            : upwards ? edge - spacing - popup.height : edge + spacing;
        popup.y = Math.round(first ? clamp(desired, area.y + margin,
            area.y + area.height - popup.height - margin) : desired);
        filled += popup.height + (first ? 0 : spacing);
        popup.visible = first || (popup.y >= area.y + margin
            && popup.y + popup.height <= area.y + area.height - margin && filled <= area.height * 0.8);
        edge = upwards ? popup.y : popup.y + popup.height;
    }
}
