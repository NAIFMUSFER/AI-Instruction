# -*- coding: utf-8 -*-
"""Release A without B2: the boxes of the table reach the review as sentences. What source do they have there?"""
import io,contextlib
with contextlib.redirect_stdout(io.StringIO()): 
    from ux_cases import *
import subprocess,json as J
js='''
import {typedLines} from '/home/user/wt/r1/public/app/core/typed-lines.mjs';
import {buildStatedProgram} from '/home/user/wt/r1/public/app/core/brief-program.mjs';
const words='فيلا ثلاث أدوار لعائلتي، واجهتها حجر.';
const boxes={building:[],rows:[{metric:'room_count',role:'bedroom',use:'bedroom',expected:'6',value:'6'}],units:'',dwelling:true,away:false};
let t=null;try{t=typedLines(words,boxes,{hidden:false,before:'',land:[]});}catch(e){t='ERR '+e.message}
let s=null;try{s=buildStatedProgram({brief:words,width:'20',depth:'30',levels:'3'});}catch(e){s='ERR '+e.message}
console.log(JSON.stringify({t,s:s.requirements?s.requirements.map(r=>[r.metric,r.expected,r.source_id,r.evidence]):s}));
'''
open('/home/user/wt/fx-out/r1/critics/ux_typed.mjs','w').write(js); print(subprocess.run(['node','/home/user/wt/fx-out/r1/critics/ux_typed.mjs'],capture_output=True,text=True).stdout[:1500])
