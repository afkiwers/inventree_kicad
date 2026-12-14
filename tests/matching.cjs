const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const ctx = {};
vm.runInNewContext(fs.readFileSync('inventree_kicad/templates/inventree_kicad/matching.html','utf8'), ctx);
const {evaluateRules, mappedRow} = ctx;
const symbol = {name:'LED red',fields:{Reference:'D',Color:'red',Empty:'',M:'Maker',N:'1/2'}};
function profile(priority,conditions,mode='ALL') {
    return {name:'test',configuration:{rules:{enabled:true,priority,conditions,mode}}};
}
const diode = profile(1,[['Reference','Equals','d']]);
const led = profile(2,[['Symbol name','Starts with','LED'],['Color','Ends with','ed'],
    ['Empty','Property exists',''],['Color','Property has a value',''],['Color','Contains','E'],
    ['Color','Does not equal','green'],['Color','Does not contain','black'],['Color','Does not start with','g']]);
assert.equal(evaluateRules(symbol,[diode,led]).profile,led);
assert.equal(evaluateRules(symbol,[led,led]).status,'Conflict');
assert.equal(evaluateRules(symbol,[profile(1,[['Missing','Does not equal','x']])]).status,'Unmatched');
assert.equal(evaluateRules(symbol,[profile(1,[['Empty','Property has a value',''],['Color','Equals','RED']],'ANY')]).status,'Matched');
assert.equal(evaluateRules({...symbol,error:'bad'},[led]).status,'Excluded');
const config = {manufacturer:'M',mpn:'N',description:'',category:'LED',mappings:[['Color','Colour'],['Empty','Skip']]};
const data = {categories:[[1,'LED']],templates:[[1,'','Colour'],[2,'','Skip']]};
assert.equal(JSON.stringify(mappedRow(symbol,config,3,data).parameters),'{"1":"red"}');
assert.equal(mappedRow(symbol,config,3,data).category,3);
assert.throws(()=>mappedRow(symbol,config,null,{...data,templates:[]}));
console.log('Matching and row mapping passed');