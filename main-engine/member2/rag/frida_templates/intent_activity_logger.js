// @id: intent-activity-logger
// @title: Exported Component Intent Tracer
// @owasp: MASVS-PLATFORM-1
// @tags: platform, intent, exported_component, deeplink
// @desc: Logs startActivity intents and their extras, revealing how exported activities
//        and deep links (e.g. bank://, agoat://) can be driven from outside the app.
// @applies_to: exported_components
Java.perform(function () {
  var Activity = Java.use('android.app.Activity');
  Activity.startActivity.overload('android.content.Intent').implementation = function (intent) {
    console.log('[INTENT] ' + intent.getComponent() + ' data=' + intent.getDataString());
    return this.startActivity(intent);
  };
});
