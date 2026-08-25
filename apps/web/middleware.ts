import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

/** Refresh the Supabase session on every request and gate the app:
 * signed out -> /login; signed in -> app (per-page code sends users without
 * an organization to /onboarding). */
/** How long the session check may take before the request goes on without it.
 *
 * Edge middleware is killed at 25s, and a single unbounded network call is
 * enough to reach that: production answered /stav with
 * MIDDLEWARE_INVOCATION_TIMEOUT while Supabase itself was responding in 60ms
 * to everything else, so the hang was in one request, not in the service.
 *
 * Three seconds is far longer than a healthy check (tens of milliseconds) and
 * far shorter than the limit. On timeout the caller is treated as signed out,
 * which fails closed: a protected page redirects to /login rather than
 * rendering, and the worst case is one wasted redirect instead of a 504 and a
 * dead tab.
 */
const SESSION_CHECK_MS = 3_000;

async function currentUser(supabase: ReturnType<typeof createServerClient>) {
  try {
    const result = await Promise.race([
      supabase.auth.getUser(),
      new Promise<null>((resolve) =>
        setTimeout(() => resolve(null), SESSION_CHECK_MS),
      ),
    ]);
    return result?.data?.user ?? null;
  } catch {
    // An auth service that errors is not a reason to serve a 500; the caller
    // is simply not established as signed in.
    return null;
  }
}

export async function middleware(request: NextRequest) {
  const path = request.nextUrl.pathname;

  // The marketing landing needs no session at all, and it is the most-hit
  // path there is. Asking about one was a network round trip spent on a
  // question the page never reads -- and one more call against an auth
  // service this app already queries on every navigation.
  // The landing and its English twin. Both are marketing pages that read no
  // session at all, and they are the most-hit paths there are.
  if (path === "/" || path === "/en") return NextResponse.next({ request });

  let response = NextResponse.next({ request });

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll: () => request.cookies.getAll(),
        setAll: (cookiesToSet) => {
          cookiesToSet.forEach(({ name, value }) =>
            request.cookies.set(name, value),
          );
          response = NextResponse.next({ request });
          cookiesToSet.forEach(({ name, value, options }) =>
            response.cookies.set(name, value, options),
          );
        },
      },
    },
  );

  const user = await currentUser(supabase);

  // "/" returned above; the auth screen is the other page open to everyone.
  const isPublic = path === "/login";

  if (!user && !isPublic) {
    return NextResponse.redirect(new URL("/login", request.url));
  }
  // A signed-in user has no reason to sit on the auth screen; send them to the app.
  if (user && path === "/login") {
    return NextResponse.redirect(new URL("/app", request.url));
  }
  return response;
}

export const config = {
  // Exclude Next internals and any static asset request (favicon/icons, and
  // anything under /public — images, fonts, etc.) by file extension, rather
  // than an incomplete allowlist of extensions.
  matcher: ["/((?!_next/|favicon\\.ico|apple-icon\\.png|icon\\.png|.*\\.[\\w]+$).*)"],
};
