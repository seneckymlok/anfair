import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

/** Refresh the Supabase session on every request and gate the app:
 * signed out -> /login; signed in -> app (per-page code sends users without
 * an organization to /onboarding). */
export async function middleware(request: NextRequest) {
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

  const {
    data: { user },
  } = await supabase.auth.getUser();

  const path = request.nextUrl.pathname;
  // The marketing landing ("/") and the auth screen are open to everyone; the
  // app behind them is not.
  const isPublic = path === "/" || path === "/login";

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
