import {usesMystaria} from "./rulesets.js";

// Resource values are snapshots; never infer unknown capacities or route damage.
const pool = () => ({current:null,max:null,visibility:"dm",show_bar:true});
export function blankResources() {
  return {qualifying_hero:null, health_bar:true, shimmer:{...pool(),state:null}, personal_mana:pool(),
    reserves:[], break_hours_remaining:null, knockout_count:null, unconscious:null, unconscious_hours_remaining:null};
}
export const STAT_FIELDS = [
  ["level","Level"],["str","STR"],["dex","DEX"],["end","END"],["int","INT"],["skl","SKL"],
  ["accuracy_bonus","Accuracy bonus"],["physical_attack","Physical Attack modifier"],
  ["magical_attack","Magical Attack modifier"],["technological_attack","Technological Attack modifier"],
  ["agility","Agility"],["poise","Poise"],["armor","Armor"],["armor_penetration","Armor Penetration"],
  ["physical_damage","Physical damage"],["magical_damage","Magical damage"],["energy_resistance","Energy resistance"],
  ["movement_proficiency","Effective Movement proficiency"],["movement_ft","Movement (ft)"],
  ["channel_limit","Channel Limit"],["reflex","Reflex"],["initiative_modifier","Initiative modifier"]
];
export function allPools(token) {
  const r = token.mystaria_resources ?? blankResources();
  return [
    {...token.hp,id:"health",label:"Health",show_bar:r.health_bar,color:"#f66b70"},
    {...r.shimmer,id:"shimmer",label:"Shimmer",color:"#edbc54"},
    {...r.personal_mana,id:"personal_mana",label:"Mana",color:"#5eabf8"},
    ...(r.reserves ?? []).map(p=>({...p,color:p.kind==="other"?"#b49be9":"#76c5ec"}))
  ];
}
export function nativeResourceToken(token,state) {
  return usesMystaria(state) && !token.mystaria_resources ? {...token,mystaria_resources:blankResources()} : token;
}
export function resourceRows(token) {
  if (!token.mystaria_resources) return [];
  return allPools(token).filter(p=>p.show_bar && (p.current!=null || p.max!=null))
    .map(p=>({...p,text:`${p.label} ${p.current??"?"}/${p.max??"?"}`,
      ratio:p.current!=null && p.max>0?Math.max(0,Math.min(1,p.current/p.max)):null}));
}
export function breakThreshold(token) {
  const r=token.mystaria_resources;
  return r?.qualifying_hero===true && token.hp?.max!=null && r.shimmer.max!=null
    ? Math.ceil(51*(token.hp.max+r.shimmer.max)/100) : null;
}
export const RESOURCE_ROW_HEIGHT=20;
export function drawResourceRows(ctx,rows,x,y,width) {
  if (!rows.length) return y;
  ctx.save();
  ctx.font="10px Segoe UI, sans-serif"; ctx.textAlign="left"; ctx.textBaseline="middle";
  for (const row of rows) {
    ctx.fillStyle="#101b20"; ctx.fillRect(x,y,width,RESOURCE_ROW_HEIGHT-1);
    ctx.fillStyle=row.color; ctx.fillText(row.text,x+3,y+7,Math.max(1,width-6));
    ctx.fillStyle="#354a53"; ctx.fillRect(x+3,y+13,Math.max(1,width-6),4);
    if (row.ratio!=null) {
      ctx.fillStyle=row.color; ctx.fillRect(x+3,y+13,Math.max(1,width-6)*row.ratio,4);
    }
    y+=RESOURCE_ROW_HEIGHT;
  }
  ctx.restore();
  return y;
}
