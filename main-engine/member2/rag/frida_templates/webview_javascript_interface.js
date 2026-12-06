// @id: webview-js-interface
// @title: WebView @JavascriptInterface Enumeration and Hook
// @owasp: MASVS-PLATFORM-2
// @tags: webview, javascriptinterface, platform, bridge, addjavascriptinterface
// @desc: Logs every object exposed to JavaScript via addJavascriptInterface and traces
//        calls into the bridge, revealing client-side RCE surface in hybrid apps.
// @applies_to: javascript_interfaces
Java.perform(function () {
  var WebView = Java.use('android.webkit.WebView');
  WebView.addJavascriptInterface.implementation = function (obj, name) {
    console.log('[+] addJavascriptInterface exposes "' + name + '" -> ' + obj.getClass().getName());
    return this.addJavascriptInterface(obj, name);
  };
  WebView.loadUrl.overload('java.lang.String').implementation = function (url) {
    console.log('[*] WebView.loadUrl: ' + url);
    return this.loadUrl(url);
  };
});
