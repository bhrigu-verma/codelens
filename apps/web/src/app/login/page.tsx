"use client";
/**
 * Login / Register page.
 */
import { useState } from "react";
import { useRouter } from "next/navigation";
import { CodeIcon } from "lucide-react";
import { Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui";
import { useAuth } from "@/providers/auth-provider";
import { authApi, saveTokens } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [tab, setTab] = useState<"login" | "register">("login");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Login form
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");

  // Register form
  const [regEmail, setRegEmail] = useState("");
  const [regUsername, setRegUsername] = useState("");
  const [regFullName, setRegFullName] = useState("");
  const [regPassword, setRegPassword] = useState("");
  const [regOrgName, setRegOrgName] = useState("");
  const [regOrgSlug, setRegOrgSlug] = useState("");

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(loginEmail, loginPassword);
      router.push("/dashboard");
    } catch (err: unknown) {
      setError((err as { response?: { data?: { detail?: string } } }).response?.data?.detail ?? "Invalid credentials");
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const { data } = await authApi.register({
        email: regEmail,
        username: regUsername,
        full_name: regFullName,
        password: regPassword,
        org_name: regOrgName,
        org_slug: regOrgSlug || regOrgName.toLowerCase().replace(/\s+/g, "-"),
      });
      saveTokens(data.access_token, data.refresh_token);
      router.push("/dashboard");
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string | Array<{ msg: string }> } } })
        .response?.data?.detail;
      setError(typeof msg === "string" ? msg : "Registration failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-background p-4">
      <div className="w-full max-w-md space-y-6">
        {/* Logo */}
        <div className="text-center space-y-2">
          <div className="flex items-center justify-center gap-2">
            <CodeIcon className="h-8 w-8 text-primary" />
            <span className="text-2xl font-bold">CodeLens</span>
          </div>
          <p className="text-sm text-muted-foreground">
            AI-powered code intelligence for engineering teams
          </p>
        </div>

        <Card>
          <CardHeader className="pb-2">
            <div className="flex gap-1 bg-muted p-1 rounded-md">
              {(["login", "register"] as const).map((t) => (
                <button
                  key={t}
                  className={`flex-1 py-1.5 rounded text-sm font-medium transition-colors ${
                    tab === t ? "bg-background shadow-sm" : "text-muted-foreground hover:text-foreground"
                  }`}
                  onClick={() => { setTab(t); setError(""); }}
                >
                  {t === "login" ? "Sign In" : "Register"}
                </button>
              ))}
            </div>
          </CardHeader>
          <CardContent>
            {error && (
              <div className="mb-4 text-sm text-destructive bg-destructive/10 border border-destructive/20 rounded-md px-3 py-2">
                {error}
              </div>
            )}

            {tab === "login" ? (
              <form onSubmit={handleLogin} className="space-y-4">
                <div className="space-y-2">
                  <label className="text-sm font-medium">Email</label>
                  <Input
                    type="email"
                    placeholder="you@example.com"
                    value={loginEmail}
                    onChange={(e) => setLoginEmail(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-sm font-medium">Password</label>
                  <Input
                    type="password"
                    placeholder="••••••••"
                    value={loginPassword}
                    onChange={(e) => setLoginPassword(e.target.value)}
                    required
                  />
                </div>
                <Button type="submit" className="w-full" loading={loading}>
                  Sign In
                </Button>
              </form>
            ) : (
              <form onSubmit={handleRegister} className="space-y-3">
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="text-sm font-medium">Email</label>
                    <Input type="email" value={regEmail} onChange={(e) => setRegEmail(e.target.value)} required />
                  </div>
                  <div className="space-y-1">
                    <label className="text-sm font-medium">Username</label>
                    <Input value={regUsername} onChange={(e) => setRegUsername(e.target.value)} required />
                  </div>
                </div>
                <div className="space-y-1">
                  <label className="text-sm font-medium">Full Name</label>
                  <Input value={regFullName} onChange={(e) => setRegFullName(e.target.value)} />
                </div>
                <div className="space-y-1">
                  <label className="text-sm font-medium">Password</label>
                  <Input type="password" value={regPassword} onChange={(e) => setRegPassword(e.target.value)} required />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="text-sm font-medium">Organization Name</label>
                    <Input
                      value={regOrgName}
                      onChange={(e) => {
                        setRegOrgName(e.target.value);
                        setRegOrgSlug(e.target.value.toLowerCase().replace(/\s+/g, "-").replace(/[^a-z0-9-]/g, ""));
                      }}
                      required
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-sm font-medium">Slug</label>
                    <Input value={regOrgSlug} onChange={(e) => setRegOrgSlug(e.target.value)} required />
                  </div>
                </div>
                <Button type="submit" className="w-full" loading={loading}>
                  Create Account
                </Button>
              </form>
            )}
          </CardContent>
        </Card>

        <p className="text-xs text-center text-muted-foreground">
          All AI features are free • Groq LLaMA 3.3 + HuggingFace embeddings • No credit card required
        </p>
      </div>
    </div>
  );
}
