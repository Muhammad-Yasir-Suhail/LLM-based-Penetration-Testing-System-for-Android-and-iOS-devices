// @id: clipboard-monitor
// @title: Clipboard Read/Write Monitor
// @owasp: MASVS-STORAGE-2
// @tags: storage, clipboard, data_leak
// @desc: Hooks ClipboardManager setPrimaryClip/getPrimaryClip to catch sensitive data
//        (passwords, OTPs) passing through the system clipboard.
// @applies_to: sensitive_storage
Java.perform(function () {
  var ClipboardManager = Java.use('android.content.ClipboardManager');
  ClipboardManager.setPrimaryClip.implementation = function (clip) {
    try { console.log('[CLIP] set: ' + clip.getItemAt(0).getText()); } catch (e) {}
    return this.setPrimaryClip(clip);
  };
});
