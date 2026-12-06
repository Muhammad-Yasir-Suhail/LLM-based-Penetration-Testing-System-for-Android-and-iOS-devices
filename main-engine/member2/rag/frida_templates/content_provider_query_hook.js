// @id: content-provider-query-hook
// @title: ContentResolver Query Tracer
// @owasp: MASVS-PLATFORM-2
// @tags: content_provider, platform, sqli, contentresolver
// @desc: Traces ContentResolver.query calls and their content:// URIs, mapping exported
//        providers that the adb content-query SQLi fuzzer should target.
// @applies_to: content_provider
Java.perform(function () {
  var ContentResolver = Java.use('android.content.ContentResolver');
  ContentResolver.query.overload(
    'android.net.Uri', '[Ljava.lang.String;', 'java.lang.String', '[Ljava.lang.String;', 'java.lang.String'
  ).implementation = function (uri, proj, sel, args, order) {
    console.log('[CP] query uri=' + uri + ' selection=' + sel);
    return this.query(uri, proj, sel, args, order);
  };
});
