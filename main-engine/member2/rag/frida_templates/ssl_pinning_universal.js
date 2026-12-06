// @id: ssl-pinning-universal
// @title: Universal SSL Pinning Bypass (X509TrustManager)
// @owasp: MASVS-NETWORK-1
// @tags: ssl_pinning, frida, network, checkServerTrusted, trustmanager
// @desc: Replaces the app's X509TrustManager with a permissive one so all certificates
//        are accepted, enabling Mitmproxy interception of HTTPS traffic.
// @applies_to: ssl_trustmanagers
Java.perform(function () {
  var X509TrustManager = Java.use('javax.net.ssl.X509TrustManager');
  var SSLContext = Java.use('javax.net.ssl.SSLContext');

  var TrustManager = Java.registerClass({
    name: 'com.pentest.TrustAllManager',
    implements: [X509TrustManager],
    methods: {
      checkClientTrusted: function (chain, authType) {},
      checkServerTrusted: function (chain, authType) {},
      getAcceptedIssuers: function () { return []; }
    }
  });

  var TrustManagers = [TrustManager.$new()];
  var SSLContextInit = SSLContext.init.overload(
    '[Ljavax.net.ssl.KeyManager;', '[Ljavax.net.ssl.TrustManager;', 'java.security.SecureRandom'
  );
  SSLContextInit.implementation = function (keyManager, trustManager, secureRandom) {
    SSLContextInit.call(this, keyManager, TrustManagers, secureRandom);
    console.log('[+] SSLContext initialised with a permissive TrustManager');
  };
});
