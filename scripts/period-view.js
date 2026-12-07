/* Pure browser/Node period calculations. No synthetic values or extrapolation. */
(function(root){
"use strict";
const iso=d=>d.toISOString().slice(0,10);
function monthsBefore(end,months){
  const e=new Date(end+"T00:00:00Z");
  if(!Number.isFinite(+e)||iso(e)!==end||!Number.isInteger(months)||months<=0)throw Error("Invalid date or duration");
  const target=new Date(Date.UTC(e.getUTCFullYear(),e.getUTCMonth()-months,1));
  const last=new Date(Date.UTC(target.getUTCFullYear(),target.getUTCMonth()+1,0)).getUTCDate();
  target.setUTCDate(Math.min(e.getUTCDate(),last));
  return iso(target);
}
function seriesPeriod(observations,start,end,maxGap=10){
  if(!start||!end||start>=end)return {status:"invalid_range",points:[]};
  const rows=observations.map(p=>({date:p.date,value:Number(p.value)})).filter(p=>/^\d{4}-\d{2}-\d{2}$/.test(p.date)&&Number.isFinite(p.value)&&p.value>0).sort((a,b)=>a.date.localeCompare(b.date));
  const a=rows.filter(p=>p.date<=start).at(-1), b=rows.filter(p=>p.date<=end).at(-1);
  const gap=(d,p)=>(Date.parse(d)-Date.parse(p.date))/86400000;
  if(!a||!b||a.date>=b.date||gap(start,a)>maxGap||gap(end,b)>maxGap)return {status:"insufficient_data",points:[]};
  return {status:"ok",base_date:a.date,end_date:b.date,points:rows.filter(p=>p.date>start&&p.date<=end).map(p=>({date:p.date,return_pct:(p.value/a.value-1)*100}))};
}
const api={monthsBefore,seriesPeriod};
if(typeof module==="object"&&module.exports)module.exports=api;else root.QStonePeriod=api;
})(globalThis);
