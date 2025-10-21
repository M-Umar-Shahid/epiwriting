import { useState, useEffect, useContext } from "react";
import { useNavigate } from "react-router-dom";

import { Card } from "@/components/ui/card";
import { LoginForm as CustomLoginForm } from "@/override/components/LoginForm";
import { SignupForm } from "@/override/components/SignUpForm";
import { ChainlitContext, useAuth, useConfig } from "@chainlit/react-client";

export const LoginError = new Error(
  "Error logging in. Please try again later."
);

export default function Login() {
  const { data: authConfig, user, setUserFromAPI } = useAuth();
  const { config } = useConfig();
  const apiClient = useContext(ChainlitContext);
  const navigate = useNavigate();

  const [error, setError] = useState("");
  const [isLogin, setIsLogin] = useState(true);

  // Handle cookie-based auth
  const handleCookieAuth = (json: any): void => {
    if (json?.success != true) throw LoginError;
    setUserFromAPI();
  };

  // Generic auth handler
  const handleAuth = async (jsonPromise: Promise<any>, redirectURL?: string) => {
    try {
      const json = await jsonPromise;
      handleCookieAuth(json);
      if (redirectURL) navigate(redirectURL);
    } catch (error: any) {
      setError(error.message);
    }
  };

  // Header auth
  const handleHeaderAuth = async () => {
    const jsonPromise = apiClient.headerAuth();
    await handleAuth(jsonPromise, "/");
  };

  const handlePasswordLogin = async (email: string, password: string) => {
    const formData = new FormData();
    formData.append("username", email);
    formData.append("password", password);
  
    const response = await fetch("http://localhost:8000/login", {
      method: "POST",
      body: formData,
    });
  
    if (!response.ok) {
      const errText = await response.text();
      throw new Error(errText || "Login failed");
    }
  
    const data = await response.json();
    console.log("Logged in user:", data);
  };
  
  useEffect(() => {
    if (!authConfig) return;

    if (!authConfig.requireLogin) navigate("/");
    if (authConfig.headerAuth) handleHeaderAuth();
    if (user) navigate("/");
  }, [authConfig, user]);

  return (
    <div className="min-h-screen flex items-center justify-center from-primary/5 via-background to-accent/5 p-4">
      <Card className="w-full max-w-md p-6 space-y-6">
        <div className="space-y-2 text-center">
          <h2 className="text-2xl font-bold">Epiwriting</h2>
          <p className="text-sm text-muted-foreground">
            {isLogin
              ? "Access your AI research companion for health data analysis"
              : "Join researchers transforming real-world health evidence into academic discoveries"}
          </p>
        </div>

        {isLogin ? (
          <CustomLoginForm
            error={error}
            callbackUrl="/"
            providers={authConfig?.oauthProviders || []}
            onPasswordSignIn={
              authConfig?.passwordAuth ? handlePasswordLogin : undefined
            }
            onOAuthSignIn={async (provider: string) => {
              window.location.href = apiClient.getOAuthEndpoint(provider);
            }}
          />
        ) : (
          <SignupForm setIsLogin={setIsLogin} />
        )}

        <div className="text-center text-sm">
          <button
            type="button"
            onClick={() => setIsLogin(!isLogin)}
            className="text-primary hover:underline"
          >
            {isLogin
              ? "Don't have an account? Sign up"
              : "Already have an account? Sign in"}
          </button>
        </div>
      </Card>
    </div>
  );
}
