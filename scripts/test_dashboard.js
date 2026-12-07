const assert=require("node:assert/strict");
const fs=require("node:fs");
const {monthsBefore,seriesPeriod}=require("./period-view.js");
const tests=[
()=>assert.equal(monthsBefore("2024-03-31",1),"2024-02-29"),
()=>assert.equal(monthsBefore("2026-12-07",36),"2023-12-07"),
()=>assert.equal(monthsBefore("2026-01-31",3),"2025-10-31"),
()=>{const r=seriesPeriod([{date:"2025-12-31",value:"1000"},{date:"2026-01-02",value:"1100"}],"2026-01-01","2026-01-02");assert.equal(r.status,"ok");assert.ok(Math.abs(r.points[0].return_pct-10)<1e-9)},
()=>assert.equal(seriesPeriod([{date:"2025-12-31",value:"1000"}],"2023-12-07","2026-12-07").status,"insufficient_data"),
()=>assert.equal(seriesPeriod([],"2026-01-02","2026-01-01").status,"invalid_range"),
()=>{const c=JSON.parse(fs.readFileSync("config/target-funds.json"));const s=JSON.parse(fs.readFileSync("config/sectors.json"));const f=s.groups.flatMap(g=>g.funds);assert.equal(s.groups.length,8);assert.equal(f.length,30);assert.equal(new Set(f).size,30);assert.deepEqual([...f].sort(),c.funds.map(t=>t.name).sort());assert.equal(new Set(c.funds.map(t=>t.fund_code)).size,30);assert.ok(c.funds.every(t=>t.fund_code));assert.equal(c.funds.find(t=>t.name==="채권형").fund_code,"KLVL726800H");assert.equal(c.funds.find(t=>t.name==="MMF형").fund_code,"KLVL7268039")},
()=>{const html=fs.readFileSync("index.html","utf8");for(const m of html.matchAll(/<script>([\s\S]*?)<\/script>/g))new Function(m[1]);for(const id of ["mode","start","end","groups","year","chart"])assert.ok(html.includes('id="'+id+'"'))}
];for(const t of tests)t();console.log("Dashboard checks passed: "+tests.length+"/"+tests.length);
