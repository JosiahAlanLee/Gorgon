// SPDX-License-Identifier: BSD-3-Clause
#include "../src/engine/ByteBusLan.hpp"
#include <cassert>
#include <iostream>
using namespace gorgon::lan;
int main(){
    auto h=healthWire(3,0x1234,1,2,3,4);
    assert(h.size()==64 && std::memcmp(h.data(),"BBC1",4)==0 && h[4]==2 && h[5]==3);
    assert(get(h.data(),6,2)==0x1234 && get(h.data(),8,8)==1 && get(h.data(),16,8)==2);
    assert(get(h.data(),24,8)==3 && get(h.data(),32,8)==4);
    for(size_t i=40;i<h.size();++i)assert(h[i]==255);
    Frame f{0,0x1234,1,2,3,4},out;
    assert(!Frame::decode(h.data(),h.size(),out));
    Wire vector{0x42,0x42,0x4c,0x31,1,0,0x34,0x12,1,0,0,0,0,0,0,0,2,0,0,0,0,0,0,0,3,0,0,0,0,0,0,0,4,0,0,0,0,0,0,0};
    assert(f.encode()==vector);
    assert(Frame::decode(vector.data(),vector.size(),out)&&out.word==0&&out.publications==3);
    assert(!Frame::decode(vector.data(),39,out));
    vector[4]=2;assert(!Frame::decode(vector.data(),40,out));
    Receiver r;
    Frame a{0,1,1,1,0,0};
    assert(r.accept(a,1000)&&r.word(1001)==0);
    assert(!r.accept(a,1700)&&r.word(1750)==-1);
    a.seq=2;a.publications=1;assert(r.accept(a,2000));
    a.seq=3;a.publications=0;assert(!r.accept(a,2001));
    Frame b{7,1,2,1,0,0};
    assert(!r.accept(b,2001)&&r.accept(b,2750));
    a.seq=4;assert(!r.accept(a,3500));
    b.seq=2;b.word=-1;assert(r.accept(b,3500)&&r.word(3500)==-1);
    std::cout<<"ByteBus LAN v1 codec, zero and lease passed\n";
}
