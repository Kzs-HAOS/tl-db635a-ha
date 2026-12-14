// Hook OpenSSL HMAC() 抓 X-Authorization 签名原文
'use strict';
function log(s){ send(s); }
function findExp(mod, sym) {
    try { if (typeof Module !== 'undefined' && Module.findExportByName) return Module.findExportByName(mod, sym); } catch(e){}
    try { var m=Process.getModuleByName(mod); return m.findExportByName?m.findExportByName(sym):null; } catch(e){}
    return null;
}
function toHex(p, len){
    var out=[];
    for(var i=0;i<len;i++){ out.push(('0'+p.add(i).readU8().toString(16)).slice(-2)); }
    return out.join('');
}
function readStr(p,max){ try{ if(!p||p.isNull())return null; return p.readUtf8String(max||512);}catch(e){return null;} }

function install(){
    log('=== HMAC crypto hook installing ===');
    var crypto='libcrypto.1.1.so';
    // HMAC(evp_md, key, key_len, data, data_len, md, md_len)
    var HMAC=findExp(crypto,'HMAC');
    if(HMAC){
        log('HMAC @ '+HMAC);
        Interceptor.attach(HMAC,{
            onEnter:function(args){
                this.key=args[1]; this.keylen=args[2].toInt32();
                this.data=args[3]; this.datalen=args[4].toInt32(); this.md=args[5];
                try{
                    var ks=readStr(this.key,Math.min(this.keylen,200));
                    var ds=readStr(this.data,Math.min(this.datalen,500));
                    log('>>> HMAC keylen='+this.keylen+' datalen='+this.datalen);
                    log('  key='+JSON.stringify(ks || toHex(this.key,Math.min(this.keylen,32))));
                    log('  data='+JSON.stringify(ds || toHex(this.data,Math.min(this.datalen,64))));
                }catch(e){ log('>>> HMAC err '+e); }
            },
            onLeave:function(ret){
                try{ log('<<< HMAC md='+toHex(this.md,16)); }catch(e){}
            }
        });
    } else log('[!] HMAC not found');

    // EVP_DigestSign / EVP_DigestUpdate 备选
    var EVP_DigestUpdate=findExp(crypto,'EVP_DigestUpdate');
    if(EVP_DigestUpdate){
        log('EVP_DigestUpdate @ '+EVP_DigestUpdate);
        var cnt=0;
        Interceptor.attach(EVP_DigestUpdate,{
            onEnter:function(args){
                cnt++;
                if(cnt%20===0){ // 采样
                    var s=readStr(args[1],Math.min(args[2].toInt32(),300));
                    if(s && (s.indexOf('Timestamp')>=0 || s.indexOf('1796')>=0)) log('EVP_Update: '+s);
                }
            }
        });
    }
    log('=== installed ===');
}
setTimeout(install, 2500);
