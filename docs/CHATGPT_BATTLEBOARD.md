# Fantasia Battleboard in ChatGPT

Use the Fantasia Battleboard plugin connected to the live DM board through the tunnel. Read the board
before using token names or positions. If the connection or action is unavailable, report the blocker.

| Request | Tool behavior |
| --- | --- |
| Show or preview a burst | Call `preview_burst` and report the tokens in range. The action updates the temporary DM overlay and returns a real board image in the same tool result. |
| Preview a fireball | Use a 20-foot spherical burst. Resolve the target token or grid intersection and the intended elevation. |
| Try another burst | Call `preview_burst` again to replace the overlay. |
| Clear the preview | Call `clear_hypothetical`. |
| Export the board | Use Battleboard's export tools when a file is requested. |

Use the returned Battleboard image for previews. Generate illustrations only when explicitly requested.
If image capture fails, report that the overlay was placed and give the verified hit list. The screenshot
is a DM view and can show hidden tokens. The host PC needs Battleboard, the tunnel, Chrome, and Node.js
running or available. The screenshot is carried in the plugin response and needs no public image URL.

## Short Project instruction

> For live Battleboard requests, use @Fantasia Battleboard. Read the board first. For previews use
> preview_burst and show its returned board image. If the tool is unavailable, say so. Generate
> illustrations only on explicit request. See docs/CHATGPT_BATTLEBOARD.md in MyStalker/fantasia-battleboard
> for detailed commands when GitHub is available.

## Activate after upgrading

Restart the Battleboard editor and tunnel. Refresh the Fantasia Battleboard plugin's actions and
select it in a fresh chat on your phone. Ask it to preview a 20-foot spherical fireball on a named
token. Check that the live board shows the overlay and the chat shows the corresponding screenshot.
