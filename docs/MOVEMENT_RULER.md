# Movement ruler

Click **Ruler**, then drag between two squares. The endpoint labels show the total distance in feet. The footer also shows the movement cost in squares. Hold **Shift** while dragging or clicking another square to add a waypoint to the existing route. Each new leg starts at the previous endpoint.

Use **Clear ruler** to begin a fresh route, or press **Escape** to leave ruler mode. Ordinary drags begin a fresh route. **Alt-drag**, zoom, and **Fit** position the map while measuring. Ruler endpoints always use square centers, independently of the token and region snap controls.

The ruler measures horizontal grid distance using the arena's feet-per-square setting. At the default scale, successive diagonals cost 5, 10, 5, 10 feet. Straight legs and turns preserve the diagonal count throughout the route. A new route starts with the first diagonal. The DM accounts for movement already spent earlier in the turn, terrain costs, obstacles, and altitude.

Ruler points represent selected squares. The ruler clears on reload or arena resizing. Player previews and exported PNGs use the player renderer and visibility settings.

## Range and reach

Hover over a character to see its natural melee reach. Teal outlines mark tokens within 3D reach at their own elevations. The shaded grid shows the reachable squares at the labeled elevation, which is the source's elevation while hovering and the target's elevation after picking a pair in Range. Set **Reach · ft** in **Combat stats** and save the token. Characters start at 5 feet and accept values from 0 to 50 feet. Set a creature's reach to match its stat block.

Click **Range**, then click a source and a target. When portraits overlap, select either endpoint by name in **Tokens** and click **Use selected token for range**. The line joins the nearest occupied squares and labels the 3D projectile distance at its midpoint. In the footer, **Projectile** appears between horizontal distance and signed elevation change. The melee reach check follows. Click again to start a new measurement, click an empty square to clear it, or press **Escape** to exit.

Battleboard uses the same 3D grid distance for Range and reach. A simultaneous step along two or three axes counts as one diagonal. Fractional elevation uses the corresponding fraction of the cost between the two neighboring whole-square heights. A target directly above the source by 30 feet shows 0 feet horizontal, +30 feet elevation, and 30 feet in 3D. It is out of reach for a character with 5 feet of reach.

For freely positioned tokens, the editor rounds the footprint up to whole squares and places that footprint as close to the token center as the grid allows. The DM handles cover and reach weapon restrictions. Battleboard applies the natural reach exception from [Paizo's reach FAQ](https://paizo.com/paizo/faq/v5748nruor1fm?a=v5748eaic9qda) at equal elevations, so the second diagonal is within 10 feet of natural reach on a 5-foot grid.

## Rules reference

[Pathfinder 1e Core Rulebook, Combat, Measuring Distance](https://legacy.aonprd.com/coreRulebook/combat.html#measuring-distance) specifies alternating diagonal costs. The ruler applies that sequence across all legs of the route. Grid-center snapping and clearing a route on exit are editor behavior.

## Verification

From the repository root, run the existing Python checks and the ruler fixtures with Node.js 22.4 or newer.

```powershell
py -3.10 -m unittest discover -s tests -v
node --test tests/test_ruler.mjs
node --test tests/test_reach.mjs
```

The fixtures cover cardinal movement, alternating diagonals in both directions, mixed paths, turns, duplicate waypoints, retraced paths, custom scale, and endpoint placement under pan and zoom. Browser checks cover measuring over tokens, extending and clearing a route, cancellation, ordinary movement after exit, and player preview.
