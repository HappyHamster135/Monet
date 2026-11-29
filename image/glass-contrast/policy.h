#pragma once
#include <QImage>
#include <QColor>
#include <algorithm>
#include <vector>
#include <cmath>

// Median rejects the sparse glyphs and colorful app icons in the finished glass.
inline double glassLuminance(const QImage &image) {
    std::vector<double> values;values.reserve(image.width()*image.height());
    const auto linear=[](double v) { return v<=0.04045 ? v/12.92 : std::pow((v+0.055)/1.055,2.4); };
    for(int y=0;y<image.height();++y) for(int x=0;x<image.width();++x) {
        const QColor c=image.pixelColor(x,y);
        values.push_back(0.2126*linear(c.redF())+0.7152*linear(c.greenF())+0.0722*linear(c.blueF()));
    }
    if(values.empty())return -1;
    auto middle=values.begin()+values.size()/2;std::nth_element(values.begin(),middle,values.end());return *middle;
}
struct ContrastDecision {
    bool ready=false, light=false, candidate=false;
    qint64 since=-1;
    bool observe(double value,qint64 now) {
        if(value<0 || !std::isfinite(value))return false;
        const bool next=ready ? (light ? value<0.21 : value<0.17) : value<0.19;
        if(ready && next==light) { since=-1;return false; }
        if(since<0 || candidate!=next) { candidate=next;since=now;return false; }
        if(now-since<260)return false;
        light=candidate;ready=true;since=-1;return true;
    }
};
