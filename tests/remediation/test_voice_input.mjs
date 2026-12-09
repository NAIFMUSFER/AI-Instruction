// Speaking instead of typing (launch goal «الكلام», 2026-12-09): ui/voice-input.mjs.
// The pure rules here; tests/remediation/test_connected_workspace_browser.cjs presses the
// button in the shipped workspace with a stand-in recognition.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {VOICE_LANG,VOICE_WORDS,appendSpoken,recognitionOf,voiceError} from '../../public/app/ui/voice-input.mjs';

const ROOT=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
let checks=0;const chk=(name,fn)=>{fn();checks++;};

chk('Saudi Arabic by default',()=>assert.equal(VOICE_LANG,'ar-SA'));
chk('the browser recognition is found under either name',()=>{
  const A=function(){},B=function(){};
  assert.equal(recognitionOf({SpeechRecognition:A,webkitSpeechRecognition:B}),A);
  assert.equal(recognitionOf({webkitSpeechRecognition:B}),B);
  assert.equal(recognitionOf({}),null);
  assert.equal(recognitionOf(null),null);
});
chk('spoken words join what is written with one space',()=>{
  assert.equal(appendSpoken('','فيلا من دورين'),'فيلا من دورين');
  assert.equal(appendSpoken('   ','  فيلا   من دورين '),'فيلا من دورين');
  assert.equal(appendSpoken('أرض ٢٠ × ٣٠','وأربع غرف نوم'),'أرض ٢٠ × ٣٠ وأربع غرف نوم');
  assert.equal(appendSpoken('أرض ٢٠ × ٣٠   ','مجلس'),'أرض ٢٠ × ٣٠ مجلس');
  assert.equal(appendSpoken('سطر أول\n','سطر ثانٍ'),'سطر أول\nسطر ثانٍ');
  assert.equal(appendSpoken('كما هو',''),'كما هو');
  assert.equal(appendSpoken('كما هو','   '),'كما هو');
});
chk('each failure is said in plain words, with the keyboard as the way on',()=>{
  for(const code of ['not-allowed','service-not-allowed','audio-capture'])assert.equal(voiceError(code),VOICE_WORDS.denied);
  for(const code of ['no-speech','aborted'])assert.equal(voiceError(code),VOICE_WORDS.nothing);
  assert.equal(voiceError('network'),VOICE_WORDS.offline);
  assert.equal(voiceError('language-not-supported'),VOICE_WORDS.failed);
  for(const words of [VOICE_WORDS.denied,VOICE_WORDS.offline,VOICE_WORDS.failed])assert.match(words,/لوحة المفاتيح/);
});
chk('the module sends nothing: no request of its own',()=>{
  const src=fs.readFileSync(path.join(ROOT,'public/app/ui/voice-input.mjs'),'utf8');
  for(const call of ['fetch(','XMLHttpRequest','sendBeacon','WebSocket','innerHTML'])assert.ok(!src.includes(call),call);
});
chk('the listening note says who turns the voice into text',()=>assert.match(VOICE_WORDS.listening,/Google أو Apple/));
chk('the site allows the microphone to itself only',()=>{
  const toml=fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8');
  const policy=/Permissions-Policy\s*=\s*"([^"]+)"/.exec(toml)[1];
  assert.match(policy,/(?:^|,\s*)microphone=\(self\)(?:,|$)/);
  assert.match(policy,/geolocation=\(\)/);
});
chk('the workspace offers it in the description and in the written edit',()=>{
  const ws=fs.readFileSync(path.join(ROOT,'public/app/ui/connected-workspace.mjs'),'utf8');
  assert.match(ws,/import \{attachVoiceInput\} from '\.\/voice-input\.mjs';/);
  assert.ok(ws.includes("attachVoiceInput($('cwBrief'),{after:$('cwBriefCount')});attachVoiceInput($('cwChat'));"));
});
console.log('test_voice_input: '+checks+' checks passed');
