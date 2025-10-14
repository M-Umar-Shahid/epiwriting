import { useForm } from "react-hook-form";
import { yupResolver } from "@hookform/resolvers/yup";
import * as yup from "yup";
import { Button } from "@/components/ui/button";
import { toast } from "@override/components/ui/toaster";
import { apiClient } from "@/api/apiClient";
import { useNavigate } from "react-router-dom";
import { TextField } from "@override/components/ui/textfield";

// Yup schema for login validation
const loginSchema = yup.object().shape({
  email: yup
    .string()
    .email("Invalid email format")
    .required("Email is required")
    .matches(
      /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/,
      "Email must be a valid email address (e.g., user@domain.com)"
    ),
  password: yup.string().required("Password is required"),
});

interface LoginFormData {
  email: string;
  password: string;
}

export const LoginForm = () => {
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
    reset,
  } = useForm<LoginFormData>({
    resolver: yupResolver(loginSchema),
  });
  const navigate = useNavigate();

  const onSubmit = async (data: LoginFormData) => {
    try {
      const accessToken = await apiClient.login(data.email, data.password);
      localStorage.setItem("token", accessToken);
      toast.success("Welcome back!");
      reset();
      navigate("/dashboard");
    } catch (err: any) {
      let errorMessage = err.message || "An error occurred";
      if (err.message.includes("value is not a valid email address")) {
        errorMessage = "Please enter a valid email address (e.g., user@domain.com)";
      }
      toast.error(errorMessage);
    }
  };

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
      <TextField
        id="email"
        label="Email"
        type="email"
        placeholder="you@example.com"
        register={register("email")}
        error={errors.email}
      />
      <TextField
        id="password"
        label="Password"
        type="password"
        placeholder="••••••••"
        register={register("password")}
        error={errors.password}
      />
      <Button type="submit" className="w-full" disabled={isSubmitting}>
        {isSubmitting ? "Signing In..." : "Sign In"}
      </Button>
    </form>
  );
};