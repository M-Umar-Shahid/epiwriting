import { useForm } from "react-hook-form";
import { yupResolver } from "@hookform/resolvers/yup";
import * as yup from "yup";
import { Button } from "@/components/ui/button";
import { toast } from "@/override/components/ui/toaster";
import { Dispatch, SetStateAction } from "react";
import { TextField } from "@/override/components/ui/textfield";
import api from "@/override/api/apiClient";
import { SIGNUP_ENDPOINT } from "@/override/lib/constants";

// Yup schema for signup validation
const signupSchema = yup.object().shape({
  email: yup
    .string()
    .email("Invalid email format")
    .required("Email is required")
    .matches(
      /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/,
      "Email must be a valid email address (e.g., user@domain.com)"
    ),
  name: yup
    .string()
    .required("Name is required")
    .min(2, "Name must be at least 2 characters")
    .max(50, "Name cannot exceed 50 characters")
    .matches(
      /^[a-zA-Z\s'-]+$/,
      "Name can only contain letters, spaces, apostrophes, or hyphens"
    )
    .trim(),
  password: yup
    .string()
    .min(8, "Password must be at least 8 characters")
    .matches(/[A-Z]/, "Password must contain at least one uppercase letter")
    .matches(/[a-z]/, "Password must contain at least one lowercase letter")
    .matches(/[0-9]/, "Password must contain at least one digit")
    .matches(
      /[!@#$%^&*()_+]/,
      "Password must contain at least one special character (!@#$%^&*()_+)"
    )
    .required("Password is required"),
});

interface SignupFormData {
  email: string;
  name: string;
  password: string;
}

interface SignupResponse {
  message: string;
  user?: {
    id: string;
    email: string;
    name: string;
  };
}

interface SignupFormProps {
  setIsLogin: Dispatch<SetStateAction<boolean>>;
}

export const SignupForm = ({ setIsLogin }: SignupFormProps) => {
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<SignupFormData>({
    resolver: yupResolver(signupSchema),
  });

  const onSubmit = async (data: SignupFormData) => {
    try {
      const response: SignupResponse = await api.post<SignupResponse>(
        `${SIGNUP_ENDPOINT}`,
        data
      );
      
      toast.success(response.message || "Account created successfully!");
      setIsLogin(true);
    } catch (err: any) {
      console.error("Signup error:", err);

      let message = "Signup failed. Please try again.";

      // Handle different types of errors
      if (err.name === "TypeError" && err.message.includes("fetch")) {
        message =
          "Unable to connect to server. Please check your connection and try again.";
      } else if (err.message?.includes("User already exists")) {
        message = "An account with this email already exists.";
      } else if (err.message?.includes("400")) {
        message =
          "Invalid signup data. Please check your information and try again.";
      } else if (err.message?.includes("500")) {
        message = "Server error. Please try again later.";
      } else if (typeof err?.message === "string" && err.message.length) {
        message = err.message;
      }

      toast.error(message);
    }
  };

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
      <TextField
        id="name"
        label="Name"
        type="text"
        placeholder="John Doe"
        register={register("name")}
        error={errors.name}
      />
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
        showPasswordToggle={true}
      />
      <Button type="submit" className="w-full" disabled={isSubmitting}>
        {isSubmitting ? "Signing Up..." : "Sign Up"}
      </Button>
    </form>
  );
};