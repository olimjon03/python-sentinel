const ts=require('typescript'),fs=require('fs'),assert=require('node:assert/strict')
const {JSDOM}=require('jsdom')
const dom=new JSDOM('<main></main>')
global.window=dom.window;global.document=window.document;global.FormData=window.FormData
global.IS_REACT_ACT_ENVIRONMENT=true
const {act,createElement}=require('react'),{createRoot}=require('react-dom/client')
const mod={}
new Function('exports','require',ts.transpileModule(fs.readFileSync('Admin.tsx','utf8'),{compilerOptions:{jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText)(mod,require)
const calls=[]
let denied=false
const request=async(path,method)=>{
 calls.push([path,method])
 if(denied)throw Error('403')
 return {json:async()=>path?{token:'fixture'}:{members:[],keys:[{id:'demo',scope:'results:read',created_at:'2026-01-01'}],events:[],visible_days:90}}
}
const click=label=>act(async()=>[...document.querySelectorAll('button')].find(b=>b.textContent===label).click())
;(async()=>{
 const root=createRoot(document.querySelector('main'))
 await act(async()=>root.render(createElement(mod.default,{request})))
 await click('Workspace administration')
 window.confirm=()=>false
 await click('Revoke')
 assert.equal(calls.length,1)
 window.confirm=()=>true
 await click('Rotate')
 assert.deepEqual(calls[1],['/keys/demo/rotate','POST'])
 assert.equal(document.querySelector('[type=password]').value,'fixture')
 await click('Dismiss key')
 assert(!document.querySelector('[type=password]'))
 denied=true
 await click('Refresh administration')
 assert(!document.querySelector('fieldset'))
 assert(document.body.textContent.includes('owner session'))
 console.log('panel fixture passed')
})()
