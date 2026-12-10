// Microsoft Entra ID sign-in with MSAL. The access token is sent to the API as a Bearer token.
import {
  InteractionRequiredAuthError,
  PublicClientApplication,
} from "@azure/msal-browser";

const config = window.APP_CONFIG;
const apiScope = `api://${config.clientId}/access_as_user`;

const msal = new PublicClientApplication({
  auth: {
    clientId: config.clientId,
    authority: `https://login.microsoftonline.com/${config.tenantId}`,
    // Separate page without app code: the popup must not start the app again.
    redirectUri: `${window.location.origin}/redirect.html`,
    postLogoutRedirectUri: `${window.location.origin}/`,
  },
  cache: { cacheLocation: "sessionStorage" },
});

export async function initAuth() {
  await msal.initialize();
  await msal.handleRedirectPromise();
  const [account] = msal.getAllAccounts();
  if (account) msal.setActiveAccount(account);
  return account || null;
}

export async function signIn() {
  const result = await msal.loginPopup({ scopes: [apiScope] });
  msal.setActiveAccount(result.account);
  return result.account;
}

export async function signOut() {
  await msal.logoutRedirect({ account: msal.getActiveAccount() });
}

export async function getToken() {
  const account = msal.getActiveAccount();
  if (!account) throw new Error("Not signed in");
  try {
    return (await msal.acquireTokenSilent({ scopes: [apiScope], account })).accessToken;
  } catch (err) {
    if (err instanceof InteractionRequiredAuthError) {
      return (await msal.acquireTokenPopup({ scopes: [apiScope], account })).accessToken;
    }
    throw err;
  }
}
