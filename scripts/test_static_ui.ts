import assert from 'node:assert/strict';
import { completedStageState, invocationLabel } from '../src/components/static-analysis/model';
const fixture=()=>({
 toolchain:{jadx:{status:'ok',version:'1.5.3',exit_code:0},apktool:{status:'ok',version:'2.12.1',exit_code:0}},
 artifacts:{java:10,smali:20,xml:5},
 parsing_statistics:{total:10,primary:10,fallback:0,incomplete:0,failed:0,skipped:0},
 application:{package_name:'example.fixture',version_name:'1.0',version_code:1},
 sdk:{minSdkVersion:15,targetSdkVersion:22}
});
let report=fixture();
assert.equal(completedStageState(report,'jadx'),'completed');
report.toolchain.jadx.status='failed';
assert.equal(completedStageState(report,'jadx'),'warning');
report.artifacts.java=0;
assert.equal(completedStageState(report,'jadx'),'failed');
report.toolchain.jadx.status='ok';
assert.equal(completedStageState(report,'jadx'),'warning');
report=fixture();
report.toolchain.apktool.status='unavailable';
report.artifacts.smali=0; report.artifacts.xml=0;
assert.equal(completedStageState(report,'apktool'),'failed');
report.artifacts.xml=1;
assert.equal(completedStageState(report,'apktool'),'warning');
report=fixture(); report.parsing_statistics.incomplete=2;
assert.equal(completedStageState(report,'ast'),'warning');
report=fixture(); report.parsing_statistics.total=0;
assert.equal(completedStageState(report,'ast'),'warning');
report=fixture(); report.application.package_name='';
assert.equal(completedStageState(report,'manifest'),'warning');
assert.equal(completedStageState(fixture(),'export'),'completed');
assert.equal(invocationLabel({name:'getBytes',qualifier:'"SYNTHETIC-ONLY"'}),'getBytes()');
assert.equal(invocationLabel({name:'getSharedPreferences',qualifier:'this.context'}),'this.context.getSharedPreferences()');
console.log('12 frontend presentation checks passed');
