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
// Only verified market closures are eligible for carrying the prior actual close.
function calendarPoints(points,start,end,calendar){
  if(!calendar||!start||!end||start>end)return points;
  const byDay=new Map(points.map(p=>[p.date,p]));
  const holidays=new Set(calendar.closures),out=[];
  let last=null;
  for(let t=Date.parse(start);t<=Date.parse(end);t+=86400000){
    const d=new Date(t),day=iso(d),p=byDay.get(day);
    if(p&&Number.isFinite(p.return_pct)){last={...p,source_date:p.date};out.push(last);continue;}
    const closed=day>=calendar.start&&day<=calendar.end&&(d.getUTCDay()===0||d.getUTCDay()===6||holidays.has(day));
    if(closed&&last){out.push({date:day,return_pct:last.return_pct,source_date:last.source_date,carried:true});}
    else{out.push({date:day,return_pct:null});last=null;}
  }
  return out;
}
function segments(points){
  const out=[];let run=[];
  for(const p of points){if(Number.isFinite(p.return_pct))run.push(p);else if(run.length){out.push(run);run=[]}}
  if(run.length)out.push(run);return out;
}
const api={monthsBefore,seriesPeriod,calendarPoints,segments};
if(typeof module==="object"&&module.exports)module.exports=api;else root.QStonePeriod=api;
})(globalThis);
