// SPDX-License-Identifier: BSD-3-Clause
// ByteBus LAN v1. Control-rate held words; network never executes on audio thread.
#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <random>
#include <string>
#include <thread>
#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#else
#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>
#endif

namespace gorgon { namespace lan {
constexpr uint64_t Max = 0x7fffffffffffffffULL;
constexpr uint64_t Lease = 750;
using Wire = std::array<uint8_t,40>;
template<size_t N> inline void put(std::array<uint8_t,N>& b, size_t off, uint64_t v, size_t len) {
    for(size_t i=0;i<len;++i) b[off+i]=uint8_t(v>>(8*i));
}
inline uint64_t get(const uint8_t* b,size_t off,size_t len) {
    uint64_t v=0;for(size_t i=0;i<len;++i)v|=uint64_t(b[off+i])<<(8*i);return v;
}
struct Frame {
    int word=-1;
    uint16_t stream=0;
    uint64_t session=0,seq=0,publications=0,micros=0;
    Wire encode() const {
        Wire b{};std::memcpy(b.data(),"BBL1",4);
        b[4]=word>=0?1:0;b[5]=word>=0?uint8_t(word):0;
        put(b,6,stream,2);put(b,8,session,8);put(b,16,seq,8);
        put(b,24,publications,8);put(b,32,micros,8);return b;
    }
    static bool decode(const uint8_t* b,size_t n,Frame& out) {
        if(n!=40||std::memcmp(b,"BBL1",4)||b[4]>1||(!b[4]&&b[5]))return false;
        Frame f{b[4]?int(b[5]):-1,uint16_t(get(b,6,2)),get(b,8,8),get(b,16,8),get(b,24,8),get(b,32,8)};
        if(!f.stream||!f.session||!f.seq||f.session>Max||f.seq>Max||f.publications>Max||f.micros>Max)return false;
        out=f;return true;
    }
};
inline std::array<uint8_t,64> healthWire(uint8_t flags,uint16_t stream,uint64_t session,uint64_t seq,uint64_t micros,uint64_t received) {
    std::array<uint8_t,64> b{};
    b.fill(255);
    std::memcpy(b.data(),"BBC1",4);b[4]=2;b[5]=flags;
    put(b,6,stream,2);put(b,8,session,8);put(b,16,seq,8);
    put(b,24,micros,8);put(b,32,received,8);
    return b; // portable audio timing counters not available
}
struct Receiver {
    Frame last{};uint64_t at=0;
    std::array<uint64_t,64> retired{};size_t cursor=0;
    bool accept(const Frame& f,uint64_t now) {
        if(last.session){
            if(last.session==f.session){
                if(f.seq<=last.seq||f.publications<last.publications||f.micros<last.micros)return false;
            }else{
                if(now-at<Lease||std::find(retired.begin(),retired.end(),f.session)!=retired.end())return false;
                retired[cursor++%retired.size()]=last.session;
            }
        }
        last=f;at=now;return true;
    }
    int word(uint64_t now) const {return last.session&&now-at<Lease?last.word:-1;}
};
inline bool endpoint(const std::string& text,sockaddr_in& addr) {
    auto colon=text.rfind(':');
    if(colon==std::string::npos)return false;
    auto host=text.substr(0,colon),port=text.substr(colon+1);
    if(port.empty()||port.size()>5||port.find_first_not_of("0123456789")!=std::string::npos)return false;
    unsigned p=unsigned(std::stoul(port));if(!p||p>65535)return false;
    addr={};addr.sin_family=AF_INET;addr.sin_port=htons(uint16_t(p));
    if(inet_pton(AF_INET,host.c_str(),&addr.sin_addr)!=1)return false;
    uint32_t ip=ntohl(addr.sin_addr.s_addr);
    return (ip>>24)==10||(ip>>24)==127||(ip>>16)==0xc0a8||(ip>>20)==0xac1||(ip>>16)==0xa9fe;
}
inline uint16_t stream(const char* text,uint16_t fallback){
    if(!text)return fallback;
    std::string s(text);if(s.empty()||s.size()>5||s.find_first_not_of("0123456789")!=std::string::npos)return 0;
    auto n=std::stoul(s);return n>0&&n<=65535?uint16_t(n):0;
}
class Link {
#ifdef _WIN32
    using Socket=SOCKET;
    static constexpr Socket Invalid=INVALID_SOCKET;
    bool winsock=false;
    static void closeSocket(Socket s){closesocket(s);}
    static bool nonblocking(Socket s){u_long flag=1;return ioctlsocket(s,FIONBIO,&flag)==0;}
#else
    using Socket=int;
    static constexpr Socket Invalid=-1;
    static void closeSocket(Socket s){::close(s);}
    static bool nonblocking(Socket s){return fcntl(s,F_SETFL,O_NONBLOCK)==0;}
#endif
    using Clock=std::chrono::steady_clock;
    Socket sock=Invalid;
    std::thread worker;
    std::atomic<bool> running{false},receive{false};
    static_assert(std::atomic<uint64_t>::is_always_lock_free,"ByteBus audio mailbox requires lock-free 64-bit atomics");
    std::atomic<uint64_t> outgoing{0},incoming{0};
    // Audio thread exclusively owns these fields.
    uint64_t publications=0,lastOut=0,lastIn=0;
    double age=1.;
    // Worker owns generation; persists across joined workers.
    uint64_t generation=0;
    std::string statusText="Off"; // UI only
    void publishRx(int word) {
        ++generation;
        incoming.store((generation<<9)|(word>=0?uint64_t(256|word):0),std::memory_order_release);
    }
    void loop(uint16_t tx,uint16_t rx,uint64_t session) {
        Receiver receiver;
        auto start=Clock::now(),next=start,nextHealth=start;
        uint64_t seq=0,healthSeq=0,received=0;
        bool healthRequested=false;
        auto sendFrame=[&](int word,uint64_t pub,Clock::time_point now){
            auto us=uint64_t(std::chrono::duration_cast<std::chrono::microseconds>(now-start).count());
            auto wire=Frame{word,tx,session,++seq,pub,us}.encode();
            ::send(sock,reinterpret_cast<const char*>(wire.data()),int(wire.size()),0);
        };
        int delivered=-1;
        while(running.load(std::memory_order_acquire)){
            auto now=Clock::now();
            auto ms=uint64_t(std::chrono::duration_cast<std::chrono::milliseconds>(now-start).count());
            if(now>=next){
                uint64_t v=outgoing.load(std::memory_order_acquire);
                sendFrame((v&256)?int(v&255):-1,v>>9,now);
                next=now+std::chrono::milliseconds(40);
            }
            for(int i=0;i<64;++i){
                uint8_t b[65];int n=int(::recv(sock,reinterpret_cast<char*>(b),sizeof b,0));
                if(n<=0)break;
                if(n==40 && !std::memcmp(b,"BBQ1",4) && b[4]==0 && b[5]==0
                    && get(b,6,2)==tx && get(b,8,8)==session
                    && std::all_of(b+16,b+40,[](uint8_t v){return v==0;}))
                    healthRequested=true;
                Frame f;
                if(Frame::decode(b,size_t(n),f)&&f.stream==rx&&receiver.accept(f,ms)){
                    if(received<Max)++received;
                    delivered=f.word;publishRx(delivered);
                }
            }
            if(delivered!=-1&&receiver.word(ms)==-1){delivered=-1;publishRx(-1);}
            if(healthRequested&&now>=nextHealth){
                healthRequested=false;
                nextHealth=now+std::chrono::seconds(1);
                if(healthSeq<Max)++healthSeq;
                auto us=uint64_t(std::chrono::duration_cast<std::chrono::microseconds>(now-start).count());
                auto flags=uint8_t((receive.load(std::memory_order_relaxed)?1:0)|(receiver.word(ms)>=0?2:0));
                auto wire=healthWire(flags,tx,session,healthSeq,us,received);
                ::send(sock,reinterpret_cast<const char*>(wire.data()),int(wire.size()),0);
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
        }
        sendFrame(-1,outgoing.load(std::memory_order_acquire)>>9,Clock::now());
        publishRx(-1);
    }
public:
    Link()=default;
    Link(const Link&)=delete;
    Link& operator=(const Link&)=delete;
    ~Link(){stop();}
    bool enabled()const{return running.load(std::memory_order_acquire);}
    bool receiving()const{return receive.load(std::memory_order_relaxed);}
    void setReceive(bool v){receive.store(v,std::memory_order_relaxed);}
    const std::string& status()const{return statusText;}
    bool start(const std::string& local,const std::string& peer,uint16_t tx,uint16_t rx){
        stop();
#ifdef _WIN32
        WSADATA data;
        winsock=WSAStartup(MAKEWORD(2,2),&data)==0;
        if(!winsock){statusText="Winsock unavailable";return false;}
#endif
        sockaddr_in a{},b{};
        if(!endpoint(local,a)||!endpoint(peer,b)||!tx||!rx||
            (a.sin_port==b.sin_port&&a.sin_addr.s_addr==b.sin_addr.s_addr)){
            stop();statusText="Invalid private IPv4 endpoint/stream";return false;
        }
        sock=::socket(AF_INET,SOCK_DGRAM,IPPROTO_UDP);
        if(sock==Invalid||::bind(sock,reinterpret_cast<sockaddr*>(&a),sizeof a)!=0||
           ::connect(sock,reinterpret_cast<sockaddr*>(&b),sizeof b)!=0||!nonblocking(sock)){
            stop();statusText="UDP bind/connect failed";return false;
        }
        try {
            std::random_device rd;
            uint64_t session=((uint64_t(rd())<<32)|uint64_t(rd()))&Max;
            if(!session)session=1;
            incoming.store(0,std::memory_order_release);
            running.store(true,std::memory_order_release);
            worker=std::thread([this,tx,rx,session]{loop(tx,rx,session);});
            statusText="TX "+std::to_string(tx)+" / RX "+std::to_string(rx)+" via "+peer;
            return true;
        }catch(...){stop();statusText="Worker creation failed";return false;}
    }
    bool startFromEnv(){
        const char* a=std::getenv("BYTEBUS_LAN_BIND"),*b=std::getenv("BYTEBUS_LAN_PEER");
        if(!a||!b){statusText="Set BYTEBUS_LAN_BIND and BYTEBUS_LAN_PEER";return false;}
        return start(a,b,stream(std::getenv("BYTEBUS_LAN_TX_STREAM"),2),stream(std::getenv("BYTEBUS_LAN_RX_STREAM"),1));
    }
    void stop(){
        receive.store(false,std::memory_order_relaxed);
        running.store(false,std::memory_order_release);
        if(worker.joinable())worker.join();
        if(sock!=Invalid){closeSocket(sock);sock=Invalid;}
#ifdef _WIN32
        if(winsock){WSACleanup();winsock=false;}
#endif
        incoming.store(0,std::memory_order_release);statusText="Off";
    }
    // Audio thread: exact strobe count, latest state only. No system calls or allocation.
    void publish(int word,bool strobe,bool moving){
        if(strobe&&publications<((1ULL<<55)-1))++publications;
        uint64_t v=(publications<<9)|(moving?uint64_t(256|word):0);
        if(v!=lastOut){outgoing.store(v,std::memory_order_release);lastOut=v;}
    }
    int input(double sampleTime){
        uint64_t v=incoming.load(std::memory_order_acquire);
        if(v!=lastIn){lastIn=v;age=0.;}else age+=sampleTime;
        if(!enabled()||!receiving()||age>=.75||!(v&256))return -1;
        return int(v&255);
    }
};
} }
