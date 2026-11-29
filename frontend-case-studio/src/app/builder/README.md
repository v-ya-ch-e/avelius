# Course builder

page.tsx hosts the builder. The path and step query parameters identify the requested course and step in the saved lesson structure.

The builder passes the selected course's invitation read and write actions to the sharing dialog. The dialog uses the course's confirmed publication state when it shows whether invited students can start practicing.
