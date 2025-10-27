import { useState, useEffect, useContext } from "react";
import { useNavigate } from "react-router-dom";

import { Card } from "@/components/ui/card";
import { LoginForm as CustomLoginForm } from "@/override/components/LoginForm";
import { SignupForm } from "@/override/components/SignUpForm";
import { ChainlitContext, useAuth, useConfig } from "@chainlit/react-client";
import { toast } from "@/override/components/ui/toaster";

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
  const handleAuth = async (
    jsonPromise: Promise<any>,
    redirectURL?: string
  ) => {
    try {
      const json = await jsonPromise;
      handleCookieAuth(json);
      if (redirectURL) navigate(redirectURL);
    } catch (error: any) {
      console.error("Auth error:", error);
      let errorMessage = "Login failed. Please try again later.";

      // Handle different types of errors
      if (error.status === 401 || error.message?.includes("401")) {
        errorMessage =
          "Invalid email or password. Please check your credentials and try again.";
      } else if (error.status === 403) {
        errorMessage =
          "Access denied. Please contact support if you believe this is an error.";
      } else if (error.message) {
        errorMessage = error.message;
      }

      setError(errorMessage);
      toast.error(errorMessage);
    }
  };

  // Header auth
  const handleHeaderAuth = async () => {
    const jsonPromise = apiClient.headerAuth();
    await handleAuth(jsonPromise, "/");
  };

  const handlePasswordLogin = async (email: string, password: string) => {
    try {
      const formData = new FormData();
      formData.append("username", email);
      formData.append("password", password);

      const jsonPromise = apiClient.passwordAuth(formData);
      await handleAuth(jsonPromise);
    } catch (error: any) {
      console.error("Password login error:", error);
      let errorMessage = "Login failed. Please try again later.";

      // Handle specific error cases
      if (error.status === 401 || error.message?.includes("401")) {
        errorMessage =
          "Invalid email or password. Please check your credentials and try again.";
      } else if (error.status === 403) {
        errorMessage =
          "Access denied. Please contact support if you believe this is an error.";
      } else if (error.message) {
        errorMessage = error.message;
      }

      setError(errorMessage);
      toast.error(errorMessage);
    }
  };
  
  useEffect(() => {
    if (!authConfig) return;

    if (!authConfig.requireLogin) navigate("/dashboard");
    if (authConfig.headerAuth) handleHeaderAuth();
    if (user) navigate("/dashboard");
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
          {isLogin ? (
            <span>
              Don't have an account?{" "}
              <button
                type="button"
                onClick={() => setIsLogin(false)}
                className="text-primary hover:underline font-medium"
              >
                Sign up
              </button>
            </span>
          ) : (
            <span>
              Already have an account?{" "}
              <button
                type="button"
                onClick={() => setIsLogin(true)}
                className="text-primary hover:underline font-medium"
              >
                Sign in
              </button>
            </span>
          )}
        </div>
      </Card>
    </div>
  );
}
