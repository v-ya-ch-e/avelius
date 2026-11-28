# Case Studio

Use Node 22.12 or later. Run `npm ci` and `npm run dev` from this directory. For distribution run `npm run build` and serve dist from the deployed HTTPS origin. Deploy versioned asset files with the HTML. Enter the API origin and a team-issued educator token on the connection screen. Tokens are held in memory. Opening Studio on a second origin requires CORS permission from the API.

Browser verification uses `npx playwright install chromium` followed by `npm test`. Set PLAYWRIGHT_CHROME_CHANNEL=chrome to use installed Google Chrome. The test intercepts network responses inside Playwright and never supplies data to a running product client.
