// SPDX-License-Identifier: BSD-3-Clause
// Standalone wire conformance reader/writer. No Rack ABI or network code.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <limits>
#include <string>
#include <vector>
static_assert(sizeof(float)==4 && sizeof(double)==8 &&
    std::numeric_limits<float>::is_iec559 && std::numeric_limits<double>::is_iec559);
using Bytes=std::vector<uint8_t>;
static uint64_t get(const Bytes& b,size_t at,size_t n){
    uint64_t v=0;for(size_t i=0;i<n;++i)v|=uint64_t(b[at+i])<<(8*i);return v;
}
static void put(Bytes& b,uint64_t v,size_t n){
    for(size_t i=0;i<n;++i)b.push_back(uint8_t(v>>(8*i)));
}
static float f32(uint32_t bits){float x;std::memcpy(&x,&bits,4);return x;}
static double f64(uint64_t bits){double x;std::memcpy(&x,&bits,8);return x;}
struct Lane {
    uint16_t machine,mask;
    std::array<uint32_t,8> controls;
    uint32_t gate,velocity,pitch;
};
struct Snapshot {
    uint64_t sequence,timestamp,beat;
    uint8_t playing;
    std::array<Lane,6> lanes;
};
static bool decode(const Bytes& b,Snapshot& s){
    const std::string magic="GORGLNK2";
    if(b.size()!=336||!std::equal(magic.begin(),magic.end(),b.begin())
        ||get(b,8,4)!=1||get(b,12,4)!=336||b[32]>1||get(b,33,7)!=0)return false;
    s.sequence=get(b,16,8);s.timestamp=get(b,24,8);s.playing=b[32];s.beat=get(b,40,8);
    if(!std::isfinite(f64(s.beat))||f64(s.beat)<0)return false;
    for(size_t i=0;i<6;++i){
        size_t base=48+i*48;auto& l=s.lanes[i];
        l.machine=uint16_t(get(b,base,2));l.mask=uint16_t(get(b,base+2,2));
        if((l.machine!=65535&&l.machine>191)||l.mask>255)return false;
        for(size_t j=0;j<8;++j){
            auto bits=uint32_t(get(b,base+4+j*4,4));l.controls[j]=bits;
            float x=f32(bits);
            if((l.mask&(1u<<j))?(!std::isfinite(x)||x<0||x>1):(bits!=0))return false;
        }
        l.gate=uint32_t(get(b,base+36,4));l.velocity=uint32_t(get(b,base+40,4));l.pitch=uint32_t(get(b,base+44,4));
        const float g=f32(l.gate),v=f32(l.velocity),p=f32(l.pitch);
        if((g!=0&&g!=10)||!std::isfinite(v)||v<0||v>10||!std::isfinite(p))return false;
    }
    return true;
}
static Bytes encode(const Snapshot& s){
    const std::string magic="GORGLNK2";Bytes b(magic.begin(),magic.end());
    put(b,1,4);put(b,336,4);put(b,s.sequence,8);put(b,s.timestamp,8);put(b,s.playing,1);put(b,0,7);put(b,s.beat,8);
    for(const auto& l:s.lanes){
        put(b,l.machine,2);put(b,l.mask,2);for(auto c:l.controls)put(b,c,4);
        put(b,l.gate,4);put(b,l.velocity,4);put(b,l.pitch,4);
    }
    return b;
}
int main(){
    std::string line;const std::string digits="0123456789abcdef";
    while(std::cin>>line){
        Bytes b;bool valid=line=="-"||line.size()%2==0;
        if(line!="-")for(size_t i=0;valid&&i<line.size();i+=2){
            auto a=digits.find(line[i]),c=digits.find(line[i+1]);
            if(a==std::string::npos||c==std::string::npos){valid=false;break;}
            b.push_back(uint8_t(a*16+c));
        }
        Snapshot s{};
        if(!valid||!decode(b,s)){std::cout<<"reject\n";continue;}
        for(auto x:encode(s))std::cout<<digits[x>>4]<<digits[x&15];
        std::cout<<'\n';
    }
}
