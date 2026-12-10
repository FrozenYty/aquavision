# Capture feed lifecycle

Initial state: `disconnected`. Each cell gives the next state. A self-transition ignores the event.
The matrix has 6 states x 8 events = 48 cells, with 8 cells in each row and 6 in each column.

| State | connect | session_opened | socket_ready | fallback | stop | stopped | fail | pagehide |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| disconnected | opening | disconnected | disconnected | disconnected | disconnected | disconnected | disconnected | disconnected |
| opening | opening | opening | live | polling | stopping | opening | failed | stopping |
| live | live | live | live | polling | stopping | live | failed | stopping |
| polling | polling | polling | polling | polling | stopping | polling | failed | stopping |
| stopping | stopping | stopping | stopping | stopping | stopping | disconnected | failed | stopping |
| failed | opening | failed | failed | failed | failed | failed | failed | failed |

- `connect` requests one session. `session_opened` starts its feed. The first usable socket picture
  is `socket_ready`; socket authentication alone does not prove a picture arrived.
- `fallback` keeps the session and polls its latest stored frame. An empty session has no picture;
  show the reason for the fallback and keep the disconnect control available.
- `stop` or `pagehide` cancels feed work and issues one close for any known session. Page exit uses
  a keepalive request. If a cancelled open request resolves while the page is still running, its
  session is closed without starting a feed. The server allocates an ID without creating a stored row.
- `fail` leaves the connect control available after cleanup. Late callbacks from a cancelled feed
  cannot replace the current picture or change the connection status.
