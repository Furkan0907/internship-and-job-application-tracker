import { defineConfig } from "vite";

export default defineConfig({
  build: {
    rolldownOptions: {
      // redirect.html is the sign-in return page used by MSAL popups.
      input: ["index.html", "redirect.html"],
    },
  },
});
