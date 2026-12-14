import assert from "node:assert/strict";
import {test} from "node:test";
import {gridCell,brushLine,fillRectangle} from "../battleboard/web/terrain-paint.js";

test("paint cell coordinates respect pan, zoom and bounds",()=>{
  const view={left:20,top:10,unit:15,columns:5,rows:4};
  assert.deepEqual(gridCell({x:35,y:25},view),[1,1]);
  assert.equal(gridCell({x:19,y:25},view),null);
  assert.equal(gridCell({x:95,y:25},view),null);
});
test("brush interpolates skipped pointer cells; fill works in reverse and has a size cap",()=>{
  assert.deepEqual(brushLine([0,0],[3,0]),[[0,0],[1,0],[2,0],[3,0]]);
  assert.deepEqual(brushLine([3,3],[0,0]),[[3,3],[2,2],[1,1],[0,0]]);
  assert.deepEqual(fillRectangle([2,3],[1,2]),[[1,2],[2,2],[1,3],[2,3]]);
  assert.equal(fillRectangle([0,0],[100,100]),null);
  assert.equal(brushLine([0,0],[1001,0]),null);
});
