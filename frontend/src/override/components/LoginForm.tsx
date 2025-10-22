import { useState, useEffect } from "react";
import { useForm } from "react-hook-form";
import { Button } from "@/components/ui/button";
import { TextField } from "@/override/components/ui/textfield";
import { toast } from "@override/components/ui/toaster";
import { Eye, EyeOff } from "lucide-react";

interface Props {
  error?: string;
  callbackUrl: string;
  onPasswordSignIn?: (
    email: string,
    password: string,
    callbackUrl: string
  ) => Promise<any>;
  onOAuthSignIn?: (provider: string, callbackUrl: string) => Promise<any>;
  providers?: string[];
}

interface FormValues {
  email: string;
  password: string;
}

export const LoginForm = ({
  onPasswordSignIn,
  onOAuthSignIn,
  callbackUrl,
  error,
  providers = [],
}: Props) => {
  const [errorState, setErrorState] = useState(error);
  const [showPassword, setShowPassword] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
    reset,
    watch,
  } = useForm<FormValues>();

  const onSubmit = async (data: FormValues) => {
    if (!onPasswordSignIn) return;

    // Clear any existing error state
    setErrorState("");

    try {
      await onPasswordSignIn(data.email, data.password, callbackUrl);
    } catch (err: any) {
      setErrorState(err.message || "Login failed");
    }
  };

  const clearError = () => {
    setErrorState("");
  };

  // Watch form fields and clear error when user starts typing
  const emailValue = watch("email");
  const passwordValue = watch("password");

  useEffect(() => {
    if (errorState && (emailValue || passwordValue)) {
      setErrorState("");
    }
  }, [emailValue, passwordValue, errorState]);

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
      {errorState && <div className="text-red-500">{errorState}</div>}
      <TextField
        id="email"
        label="Email"
        type="email"
        placeholder="you@example.com"
        register={register("email", { required: "Email is required" })}
        error={errors.email}
      />
      <TextField
        id="password"
        label="Password"
        type="password"
        placeholder="••••••••"
        register={register("password", { required: "Password is required" })}
        error={errors.password}
        showPasswordToggle={true}
      />
      <Button type="submit" className="w-full" disabled={isSubmitting}>
        {isSubmitting ? "Signing In..." : "Sign In"}
      </Button>

      {/* OAuth buttons if needed */}
      {onOAuthSignIn && providers.length > 0 && (
        <div className="flex flex-col gap-2">
          {providers.map((provider) => (
            <Button
              key={provider}
              variant="outline"
              onClick={() => onOAuthSignIn(provider, callbackUrl)}
            >
              Sign in with {provider}
            </Button>
          ))}
        </div>
      )}
    </form>
  );
};
