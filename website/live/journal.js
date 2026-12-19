// BetterJOUR/NAL • At the Prompt 02, DIR • Journal Z80 interpreter and cpmsim bus
// SPDX-License-Identifier: GPL-2.0-or-later
function cpu(bus) {
 const {read,write,input,output}=bus,r=new Uint8Array(12),alt=new Uint8Array(8),sz=new Uint8Array(256),par=new Uint8Array(256);
 let pc=0,sp=0,ir=0,refresh=0,iff=0,iff2=0,im=0,halt=false,idx=4;
 for(let i=0;i<256;i++){sz[i]=(i&168)|(i?0:64);par[i]=sz[i]|((i.toString(2).split('1').length&1)<<2)}
 const pair=j=>r[j]*256+r[j+1],set=(j,v)=>{r[j]=v>>8;r[j+1]=v},rp=p=>p===3?sp:pair(p===2?idx:p*2);
 function put(p,v){if(p===3)sp=v&65535;else set(p===2?idx:2*p,v)}
 function fetch(){let v=read(pc);pc=pc+1&65535;return v}
 function op(){refresh=refresh&128|(refresh+1)&127;return fetch()}
 const word=()=>fetch()+256*fetch(),rw=a=>read(a)+256*read(a+1),ww=(a,v)=>{write(a,v);write(a+1,v>>8)},signed=v=>(v<<24)>>24;
 function push(v){sp=sp-2&65535;ww(sp,v)}
 function pop(){let v=rw(sp);sp=sp+2&65535;return v}
 function cond(y){return !!(r[6]&[64,1,4,128][y>>1])===!!(y&1)}
 function reg(n){return n===4||n===5?idx+n-4:n}
 function disp(){return pair(idx)+(idx===4?0:signed(fetch()))&65535}
 function alu(y,b){
 let a=r[7],v,f;
 if(y<4||y===7){
 let sub=y>=2,c=y===1||y===3?r[6]&1:0;
 v=sub?a-b-c:a+b+c;
 f=sz[v&255]|((a^b^v)&16)|((v>>8)&1)|(sub?2:0)|(((sub?a^b:~(a^b))&(a^v)&128)>>5);
 if(y===7)f=f&~40|b&40;
 }else{v=y===4?a&b:y===5?a^b:a|b;f=par[v]|(y===4?16:0)}
 r[6]=f;if(y!==7)r[7]=v
 }
 function rot(y,v){
 const c=r[6]&1,bit=y%2?v&1:v>>7;
 let b=[v*2+bit,(v>>1)+bit*128,v*2+c,(v>>1)+128*c,v*2,(v>>1)|(v&128),v*2+1,v>>1][y]&255;
 r[6]=par[b]|bit;return b
 }
 function cb(){
 let ix=idx!==4,a=disp(),k=ix?fetch():op(),x=k>>6,y=k>>3&7,z=k&7,m=ix||z===6,v=m?read(a):r[z];
 if(x===1){let t=v&(1<<y);r[6]=(r[6]&1)|16|(t?t&128:68)|((ix?a>>8:v)&40);return}
 v=x===0?rot(y,v):x===2?v&~(1<<y):v|(1<<y);
 if(m)write(a,v);if(z!==6)r[z]=v
 }
 function ed(){
 idx=4;let k=op(),y=k>>3&7,p=y>>1,q=y&1,z=k&7,a,b,v,f;
 if(k>=64&&k<128){switch(z){
 case 0:v=input(r[1]);if(y!==6)r[y]=v;r[6]=r[6]&1|par[v];break;
 case 1:output(r[1],y===6?0:r[y]);break;
 case 2:a=pair(4);b=rp(p);v=q?a+b+(r[6]&1):a-b-(r[6]&1);set(4,v);
 r[6]=(v>>8&168)|((v&65535)?0:64)|(v>>16&1)|((a^b^v)>>8&16)|(((q?~(a^b):a^b)&(a^v)&32768)>>13)|(q?0:2);break;
 case 3:a=word();if(q)put(p,rw(a));else ww(a,rp(p));break;
 case 4:v=r[7];r[7]=0;alu(2,v);break;
 case 5:pc=pop();iff=iff2;break;
 case 6:im=[0,0,1,2,0,0,1,2][y];break;
 case 7:if(y===0)ir=r[7];else if(y===1)refresh=r[7];else if(y<4){r[7]=y===2?ir:refresh;r[6]=sz[r[7]]|(r[6]&1)|(iff2?4:0)}
 else if(y<6){a=pair(4);v=read(a);b=r[7];write(a,y===4?(b<<4)|(v>>4):(v<<4)|(b&15));r[7]=(b&240)|(y===4?v&15:v>>4);r[6]=par[r[7]]|(r[6]&1)}break
 }return}
 if((k&228)!==160)return;
 let inc=k&8?-1:1,hl=pair(4),bc=pair(0),again;
 v=z===2?input(r[1]):read(hl);set(4,hl+inc);
 if(z<2){
 set(0,--bc);again=bc!==0;
 if(!z){write(pair(2),v);set(2,pair(2)+inc);f=r[6]&193;b=r[7]+v}
 else{b=r[7]-v;let h=(r[7]^v^b)&16;f=(r[6]&1)|2|h|(sz[b&255]&192);again=again&&!!b;if(h)b--}
 r[6]=f|(bc?4:0)|(b&8)|(b&2)<<4
 }else{
 r[0]--;again=!!r[0];if(z===2)write(hl,v);else output(r[1],v);
 let t=v+(z===2?r[1]+inc&255:r[5]);r[6]=sz[r[0]]|(v&128?2:0)|(t>255?17:0)|(par[(t&7)^r[0]]&4)
 }
 if((k&16)&&again)pc=pc-2&65535
 }
 function step(){
 let k=op();idx=4;
 let prefixes=0;while(k===221||k===253){if(++prefixes>65536)throw Error("Endless prefix stream");idx=k===221?8:10;k=op()}
 if(k===203)return cb();if(k===237)return ed();
 let x=k>>6,y=k>>3&7,z=k&7,p=y>>1,q=y&1,a,b,v,f=r[6],h;
 if(x===1){
 if(k===118){halt=true;return}
 if(y===6)write(disp(),r[z]);else if(z===6)r[y]=read(disp());else r[reg(y)]=r[reg(z)];return
 }
 if(x===2)return alu(y,z===6?read(disp()):r[reg(z)]);
 if(!x){switch(z){
 case 0:if(!y)return;if(y===1){for(let j=6;j<8;j++){v=r[j];r[j]=alt[j];alt[j]=v}return}
 v=signed(fetch());if(y===2?--r[0]:y===3||cond(y-4))pc=pc+v&65535;break;
 case 1:if(!q)put(p,word());else{a=pair(idx);b=rp(p);v=a+b;set(idx,v);r[6]=(f&196)|(v>>8&40)|((a^b^v)>>8&16)|(v>>16)}break;
 case 2:a=p<2?rp(p):word();if(q){if(p===2)set(idx,rw(a));else r[7]=read(a)}else if(p===2)ww(a,pair(idx));else write(a,r[7]);break;
 case 3:put(p,rp(p)+(q?-1:1));break;
 case 4:case 5:a=y===6?disp():reg(y);b=y===6?read(a):r[a];v=b+(z===4?1:-1)&255;
 r[6]=sz[v]|(f&1)|((b^v)&16)|(z===4?b===127?4:0:b===128?6:2);
 if(y===6)write(a,v);else r[a]=v;break;
 case 6:if(y===6){a=disp();write(a,fetch())}else r[reg(y)]=fetch();break;
 case 7:a=r[7];if(y<4){r[7]=rot(y,a);r[6]=(f&196)|(r[6]&41)}
 else if(y===4){let c=(f&1)||a>153,t=((f&16)||(a&15)>9?6:0)+(c?96:0);r[7]=a+(f&2?-t:t);r[6]=par[r[7]]|(f&2)|((a^r[7])&16)|(c?1:0)}
 else if(y===5){r[7]^=255;r[6]=f&197|18|r[7]&40}
 else r[6]=f&196|a&40|(y===7&&f&1?16:1);break
 }return}
 switch(z){
 case 0:if(cond(y))pc=pop();break;
 case 1:if(!q){v=pop();if(p===3){r[7]=v>>8;r[6]=v}else put(p,v)}
 else if(!p)pc=pop();else if(p===1){for(let j=0;j<6;j++){v=r[j];r[j]=alt[j];alt[j]=v}}
 else if(p===2)pc=pair(idx);else sp=pair(idx);break;
 case 2:a=word();if(cond(y))pc=a;break;
 case 3:switch(y){
 case 0:pc=word();break;
 case 2:output(fetch(),r[7]);break;
 case 3:r[7]=input(fetch());break;
 case 4:v=rw(sp);ww(sp,pair(idx));set(idx,v);break;
 case 5:v=pair(2);set(2,pair(4));set(4,v);break;
 case 6:case 7:iff=iff2=y&1;break}break;
 case 4:a=word();if(cond(y)){push(pc);pc=a}break;
 case 5:if(q){a=word();push(pc);pc=a}else push(p===3?r[7]*256+r[6]:rp(p));break;
 case 6:alu(y,fetch());break;
 case 7:push(pc);pc=y*8
 }
 }
 return {step,get pc(){return pc},get halted(){return halt},r}
}
// Banked 1.0.1 TIME uses the factory RTC80 BCD clock and CP/M day count.
function rtc80(command) {
 const now = new Date();
 const days = 1 + (Date.UTC(now.getFullYear(),now.getMonth(),now.getDate()) - Date.UTC(1978,0,1))/86400000;
 const bcd = n => Math.floor(n/10)*16 + n%10;
 return [bcd(now.getSeconds()),bcd(now.getMinutes()),bcd(now.getHours()),days&255,(days>>8)&255][command] ?? 0;
}
function Machine(images,emit){
 const mem=new Uint8Array(3*65536),ports=new Uint8Array(256),queue=[],geo=images.map(()=>new Uint8Array([77,0,26,0,128,0,0,0,0,0,0,0,0]));
 mem.set(images[0].subarray(0,128));ports[20]=1;
 let split=65536,base=0,reads=0,writes=0,sw=0,count=0,idle=0;
 function read(a){a&=65535;return mem[a<split?base+a:a]}
 function write(a,v){a&=65535;if(a<split)mem[base+a]=v;else if(!ports[23])mem[a]=v}
 function disk(cmd){
 const d=ports[10],g=geo[d],img=images[d];if(!g)return 1;
 const t=ports[11],s=ports[12]+256*ports[17],dma=ports[15]+256*ports[16],w=i=>g[i]+256*g[i+1];
 const len=g[12]?w(10):w(4),pos=g[12]?t*w(6)+w(8):(t*w(2)+s-1)*len;
 if(dma+len>65536||!len||len>16384||pos<0||pos+len>img.length)return 3;
 if(cmd===0){reads++;for(let i=0;i<len;i++)write(dma+i,img[pos+i])}
 else if(cmd===1){writes++;for(let i=0;i<len;i++)img[pos+i]=read(dma+i)}
 else return 7;return 0
 }
 function input(p){
 switch(p){case 0:if(!queue.length)idle++;return queue.length?255:0;
 case 1:idle=0;return queue.shift()??0;
 case 19:return ports[18]===127?2:geo[ports[10]]?.[ports[18]]??255;
 case 26:return rtc80(ports[25]);
 default:return ports[p]}
 }
 function output(p,v){ports[p]=v;
 switch(p){case 1:idle=0;emit(v);break;case 13:ports[14]=disk(v);break;
 case 19:if(geo[ports[10]])geo[ports[10]][ports[18]]=v;break;
 case 21:if(v>=ports[20])throw Error('Bank '+v);base=v*65536;sw++;break;
 case 22:split=v*256;break}
 }
 const proc=cpu({read,write,input,output});
 function run(n){idle=0;let i=0;while(i<n&&!proc.halted&&idle<180){proc.step();i++}count+=i;return idle>=180}
 return {run,proc,queue,ports,geo,mem,get stats(){return {count,reads,writes,sw,pc:proc.pc.toString(16),bank:ports[21],split}}}
}
