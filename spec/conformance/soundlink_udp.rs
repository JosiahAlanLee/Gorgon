// SPDX-License-Identifier: BSD-3-Clause
//! Independent Rust wire conformance reader/writer, not runtime code.
use std::io::{self,BufRead};
#[derive(Clone,Copy,Default)]
struct Lane{machine:i16,mask:u16,controls:[f32;8],gate:f32,velocity:f32,pitch:f32}
struct Snapshot{sequence:u64,timestamp:u64,playing:u8,beat:f64,lanes:[Lane;6]}
fn u16_at(b:&[u8],i:usize)->u16{u16::from_le_bytes(b[i..i+2].try_into().unwrap())}
fn u32_at(b:&[u8],i:usize)->u32{u32::from_le_bytes(b[i..i+4].try_into().unwrap())}
fn u64_at(b:&[u8],i:usize)->u64{u64::from_le_bytes(b[i..i+8].try_into().unwrap())}
fn f32_at(b:&[u8],i:usize)->f32{f32::from_bits(u32_at(b,i))}
fn decode(b:&[u8])->Option<Snapshot>{
    if b.len()!=336||&b[..8]!=b"GORGLNK2"||u32_at(b,8)!=1||u32_at(b,12)!=336||b[32]>1
        ||b[33..40].iter().any(|&x|x!=0){return None;}
    let beat=f64::from_bits(u64_at(b,40));
    if !beat.is_finite()||beat<0.0{return None;}
    let mut lanes=[Lane::default();6];
    for (i,l) in lanes.iter_mut().enumerate(){
        let p=48+48*i;
        l.machine=i16::from_le_bytes(b[p..p+2].try_into().unwrap());
        l.mask=u16_at(b,p+2);
        if !(-1..=191).contains(&l.machine)||l.mask>255{return None;}
        for (j,x) in l.controls.iter_mut().enumerate(){
            *x=f32_at(b,p+4+j*4);
            if if l.mask&(1<<j)!=0{!(0.0..=1.0).contains(x)}else{x.to_bits()!=0}{return None;}
        }
        l.gate=f32_at(b,p+36);l.velocity=f32_at(b,p+40);l.pitch=f32_at(b,p+44);
        if !(l.gate==0.0||l.gate==10.0)||!(0.0..=10.0).contains(&l.velocity)||!l.pitch.is_finite(){return None;}
    }
    Some(Snapshot{sequence:u64_at(b,16),timestamp:u64_at(b,24),playing:b[32],beat,lanes})
}
fn encode(s:Snapshot)->Vec<u8>{
    let mut b=b"GORGLNK2".to_vec();
    b.extend(1u32.to_le_bytes());b.extend(336u32.to_le_bytes());
    b.extend(s.sequence.to_le_bytes());b.extend(s.timestamp.to_le_bytes());
    b.push(s.playing);b.extend([0;7]);b.extend(s.beat.to_le_bytes());
    for l in s.lanes{
        b.extend(l.machine.to_le_bytes());b.extend(l.mask.to_le_bytes());
        for x in l.controls{b.extend(x.to_le_bytes());}
        b.extend(l.gate.to_le_bytes());b.extend(l.velocity.to_le_bytes());b.extend(l.pitch.to_le_bytes());
    }
    b
}
fn from_hex(s:&str)->Option<Vec<u8>>{
    if s=="-"{return Some(vec![]);}
    if s.len()%2!=0||!s.is_ascii(){return None;}
    (0..s.len()).step_by(2).map(|i|u8::from_str_radix(&s[i..i+2],16).ok()).collect()
}
fn main(){
    for line in io::stdin().lock().lines(){
        let line=line.expect("stdin");
        match from_hex(line.trim()).and_then(|b|decode(&b)){
            Some(s)=>{for x in encode(s){print!("{x:02x}");}println!();}
            None=>println!("reject"),
        }
    }
}
