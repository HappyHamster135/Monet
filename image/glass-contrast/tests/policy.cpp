#include "policy.h"
#include <QtTest>
class PolicyTest : public QObject {
    Q_OBJECT
private Q_SLOTS:
    void backgrounds() {
        QImage image(32,8,QImage::Format_RGBA8888);image.fill(QColor("#181818"));
        for(int x=0;x<8;++x)image.setPixelColor(x,2,Qt::white);
        QVERIFY(glassLuminance(image)<0.03);
        image.fill(QColor("#eeeeee"));QVERIFY(glassLuminance(image)>0.8);
    }
    void settlingAndHysteresis() {
        ContrastDecision d;
        QVERIFY(!d.observe(.02,0));QVERIFY(!d.ready);
        QVERIFY(!d.observe(.02,100));QVERIFY(d.observe(.02,300));QVERIFY(d.light);
        QVERIFY(!d.observe(.20,400));QVERIFY(d.light);
        QVERIFY(!d.observe(.8,500));QVERIFY(!d.observe(.1,600));QVERIFY(d.light);
        QVERIFY(!d.observe(.8,700));QVERIFY(d.observe(.8,1000));QVERIFY(!d.light);
        QVERIFY(!d.observe(.18,1100));QVERIFY(!d.light);
        QVERIFY(!d.observe(-1,1200));QVERIFY(!d.light);
    }
};
QTEST_GUILESS_MAIN(PolicyTest)
#include "policy.moc"
