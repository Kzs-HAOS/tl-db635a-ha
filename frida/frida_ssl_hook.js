// Hook OpenSSL SSL_write/SSL_read 抓 HTTPS 明文（加密前/解密后）
'use strict';
function log(s){ send(s); }

function findExp(mod, sym) {
    try { if (typeof Module !== 'undefined' && Module.findExportByName) return Module.findExportByName(mod, sym); } catch(e){}
    try { var m = Process.getModuleByName(mod); return m.findExportByName ? m.findExportByName(sym) : null; } catch(e){}
    return null;
}

function install() {
    log('=== installing SSL hooks ===');
    var libs = ['libssl.1.1.so', 'libssl.so', 'libssl.so.1.1'];
    var sslmod = null;
    for (var i=0;i<libs.length;i++){
        try { Process.getModuleByName(libs[i]); sslmod = libs[i]; break; } catch(e){}
    }
    if (!sslmod) {
        var mods = Process.enumerateModules();
        for (var j=0;j<mods.length;j++){ if (mods[j].name.indexOf('libssl')===0){ sslmod=mods[j].name; break; } }
    }
    if (!sslmod) { log('[!] no ssl module'); return; }
    log('ssl module: ' + sslmod);

    var SSL_write = findExp(sslmod, 'SSL_write');
    var SSL_read = findExp(sslmod, 'SSL_read');
    var SSL_get_fd = findExp(sslmod, 'SSL_get_fd');
    log('SSL_write @ ' + SSL_write + ' SSL_read @ ' + SSL_read);

    function dumpBuf(buf, len, label) {
        try {
            if (len <= 0 || len > 20000) return;
            var s = buf.readUtf8String(len);
            if (!s) return;
            // 只打印看起来像 HTTP/JSON 的内容
            if (/^(GET|POST|PUT|DELETE|HTTP)|\{|wake|device|token|method/i.test(s)) {
                log('--- ' + label + ' len=' + len + ' ---');
                log(s.substring(0, 3000));
            }
        } catch(e) {}
    }

    if (SSL_write) {
        Interceptor.attach(SSL_write, {
            onEnter: function(args) {
                dumpBuf(args[1], args[2].toInt32(), 'SSL_WRITE (request)');
            }
        });
    }
    if (SSL_read) {
        Interceptor.attach(SSL_read, {
            onLeave: function(retval) {
                if (retval.toInt32() > 0 && this.buf) {
                    dumpBuf(this.buf, retval.toInt32(), 'SSL_READ (response)');
                }
            },
            onEnter: function(args) { this.buf = args[1]; }
        });
    }
    log('=== SSL hooks installed ===');
}
setTimeout(install, 3000);
