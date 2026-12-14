// Grid coordinates only, no game-specific movement or terrain mechanics.
export const MAX_PAINT_TILES=1000;

export function gridCell(point, view) {
  const x=Math.floor((point.x-view.left)/view.unit),y=Math.floor((point.y-view.top)/view.unit);
  return x>=0&&x<view.columns&&y>=0&&y<view.rows?[x,y]:null;
}

export function brushLine(from, to) {
  let [x,y]=from;
  const [tx,ty]=to,dx=Math.abs(tx-x),dy=-Math.abs(ty-y),sx=x<tx?1:-1,sy=y<ty?1:-1;
  let error=dx+dy;
  const result=[];
  while(true){
    if(result.length>=MAX_PAINT_TILES)return null;
    result.push([x,y]);
    if(x===tx&&y===ty)return result;
    const twice=2*error;
    if(twice>=dy){error+=dy;x+=sx;}
    if(twice<=dx){error+=dx;y+=sy;}
  }
}

export function fillRectangle(from,to) {
  const left=Math.min(from[0],to[0]),right=Math.max(from[0],to[0]);
  const top=Math.min(from[1],to[1]),bottom=Math.max(from[1],to[1]);
  if((right-left+1)*(bottom-top+1)>MAX_PAINT_TILES)return null;
  const result=[];
  for(let y=top;y<=bottom;y++)for(let x=left;x<=right;x++)result.push([x,y]);
  return result;
}
