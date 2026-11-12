# Movement ruler

Click **Ruler**, then drag between two squares. The endpoint labels show the total distance in feet. The footer also shows the movement cost in squares. Hold **Shift** while dragging or clicking another square to add a waypoint to the existing route. Each new leg starts at the previous endpoint.

Use **Clear ruler** to begin a fresh route, or press **Escape** to leave ruler mode. Ordinary drags begin a fresh route. **Alt-drag**, zoom, and **Fit** position the map while measuring. Ruler endpoints always use square centers, independently of the token and region snap controls.

The ruler measures horizontal grid distance using the arena's feet-per-square setting. At the default scale, successive diagonals cost 5, 10, 5, 10 feet. Straight legs and turns preserve the diagonal count throughout the route. A new route starts with the first diagonal. The DM accounts for movement already spent earlier in the turn, terrain costs, obstacles, and altitude.

Character footprint, reach, line of sight, collision, flight, and area templates belong to subsequent tactical work. Ruler points represent selected squares. Measuring changes the editor view. The ruler clears on reload or arena resizing. Player previews and exported PNGs use the player renderer and visibility settings.

## Rules reference

[Pathfinder 1e Core Rulebook, Combat, Measuring Distance](https://legacy.aonprd.com/coreRulebook/combat.html#measuring-distance) specifies alternating diagonal costs. The ruler applies that sequence across all legs of the route. Grid-center snapping and clearing a route on exit are editor behavior.

## Verification

From the repository root, run the existing Python checks and the ruler fixtures with Node.js 22.4 or newer.

```powershell
py -3.10 -m unittest discover -s tests -v
node --test tests/test_ruler.mjs
```

The fixtures cover cardinal movement, alternating diagonals in both directions, mixed paths, turns, duplicate waypoints, retraced paths, custom scale, and endpoint placement under pan and zoom. Browser checks cover measuring over tokens, extending and clearing a route, cancellation, ordinary movement after exit, and player preview.
