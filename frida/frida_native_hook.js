// Native hook：拦截 P2P URL 生成和预览启动，打印返回值
'use strict';

var lib = 'libIPCMediaPlayer.so';

function getExport(moduleName, symbol) {
    try {
        if (typeof Module !== 'undefined' && Module.findExportByName) {
            return Module.findExportByName(moduleName, symbol);
        }
    } catch (e) {}
    try {
        var m = Process.getModuleByName(moduleName);
        return m.findExportByName ? m.findExportByName(symbol) : null;
    } catch (e) {}
    return null;
}

function hookExport(mangled, label) {
    var addr = null;
    try {
        addr = getExport(lib, mangled);
    } catch (e) {
        console.log('[!] lookup error: ' + e);
        return;
    }
    if (!addr) {
        console.log('[!] not found: ' + label + ' (' + mangled + ')');
        return;
    }
    console.log('[*] hooking ' + label + ' @ ' + addr);
    Interceptor.attach(addr, {
        onEnter: function (args) {
            console.log('--- ' + label + ' ENTER ---');
            // 打印前几个指针参数指向的字符串
            for (var i = 0; i < 6; i++) {
                try {
                    if (args[i] && !args[i].isNull()) {
                        var s = args[i].readCString(200);
                        if (s && s.length > 2) console.log('  arg[' + i + '] str: ' + s);
                    }
                } catch (e) {}
            }
        },
        onLeave: function (retval) {
            try {
                if (retval && !retval.isNull()) {
                    var s = retval.readCString(500);
                    if (s) console.log('  >>> ' + label + ' RET str: ' + s);
                    else console.log('  >>> ' + label + ' RET ptr: ' + retval);
                } else {
                    console.log('  >>> ' + label + ' RET null');
                }
            } catch (e) {
                console.log('  >>> ' + label + ' RET: ' + retval);
            }
        }
    });
}

setTimeout(function () {
    console.log('=== native hooks installing ===');
    // 等 so 加载
    var mods = Process.enumerateModules();
    var found = false;
    for (var i = 0; i < mods.length; i++) {
        if (mods[i].name === lib) found = true;
    }
    if (!found) {
        console.log('[!] ' + lib + ' not loaded yet, retry...');
        setTimeout(arguments.callee, 1000);
        return;
    }
    console.log('[+] ' + lib + ' loaded');

    // P2P 参数
    hookExport('_ZN11TPP2PParams16GenerateLocalUrlEv', 'GenerateLocalUrl');
    hookExport('_ZN11TPP2PParams13GetStrChannelEv', 'GetStrChannel');

    // 预览启动
    hookExport('_ZN17DeviceMediaPlayer12StartPreviewER13DeviceMediaIDibb', 'StartPreview');

    // media uri provider
    hookExport('_ZN19IPCMediaUriProvider14GetPanoramaUrlERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEib', 'GetPanoramaUrl');

    console.log('=== hooks installed ===');
}, 2000);
