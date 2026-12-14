# Intelligent Home - Twinkly

Builds your own effects for the Twinkly tree and sends them to it as a movie. The page is in the sidebar ("Tree effects").

## Set up
1. Open the add-on Configuration. Set `tree_host` to the tree's address on the home network. Save and start the add-on.
2. The tree must be reachable from Home Assistant. The add-on never talks outside the home network.

## What it does
- **Build:** pick a pattern (twinkle, chase, rainbow, fade), 1 to 3 colours a speed (1 slow, 10 fast) and a smoothness (1 to 10).
- **Smoothness (update frequency):** for fade and rainbow. Higher means more, smaller steps and more updates per second, with the same overall speed. Fade uses 10 x smoothness steps per colour change (old effects get 5, so 50 steps instead of the old fixed 24); rainbow uses 12 x smoothness frames per cycle (5 = the old 60). The tree holds at most 240 frames, and frames shorter than 20 ms are not used; when either limit applies the page says so under the slider. Chase and twinkle ignore it. The 20 ms floor is an assumption and is untested on the real tree.
- **Preview:** turns the tree on for one minute, then goes back to what it was doing (off, a built-in effect, or your last applied effect).
- **Save, Apply, Edit, Delete:** saved effects are kept in the add-on's own database. Apply sends the effect to the tree. If the tree is off it stays off and shows the effect when it next comes on.
- Up to 50 saved effects.

## What it does not do
- It never writes the tree's own timer. Home Assistant automations (`twinkly_tree_on`, `twinkly_tree_off`) switch the tree on and off.
- It never changes the tree's built-in effects. Pick one again with `light.twinkly` or `select.twinkly_mode`.
- A preview or apply replaces the movie stored on the tree.

## How it talks to the tree
Login and verify (the device challenge-response), then `led/mode`, `led/movie/full` and `led/movie/config` (older firmware: `led/movies/new` and `led/movies/full`). Checked read-only on a TWS250STV (login, mode, gestalt). Uploading a movie is untested until the first preview.

## Ports
8825 health (`/healthz`, `/status`). The page uses ingress only.

## Restore
Stop the add-on. Pick a built-in effect in Home Assistant. Nothing else depends on it.
