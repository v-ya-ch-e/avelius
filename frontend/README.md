# Original Case Studio prototype

The deployed educator workspace is [frontend-case-studio](../frontend-case-studio/README.md). This directory contains the initial v1 prototype and its local interface tests.

Use Node 22.12 or later. Run `npm ci` and `npm run dev` from this directory. For distribution run `npm run build` and serve dist from the deployed HTTPS origin. Deploy versioned asset files with the HTML. Studio opens the editor using `https://doubleu.team/v1/`. Demo API requests omit bearer headers and browser credentials. When Studio is served elsewhere, the API must allow that origin through CORS.

Browser verification uses `npx playwright install chromium` followed by `npm test`. Set PLAYWRIGHT_CHROME_CHANNEL=chrome to use installed Google Chrome. The test intercepts network responses inside Playwright and never supplies data to a running product client.
