import { useForm } from "react-hook-form";
import { yupResolver } from "@hookform/resolvers/yup";
import * as yup from "yup";
import { Button } from "@/components/ui/button";
import { toast } from "@override/components/ui/toaster";
import { apiClient } from "@/api/apiClient";
import { Dispatch, SetStateAction } from "react";
import { TextField } from "@override/components/ui/textfield";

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

interface SignupFormProps {
  setIsLogin: Dispatch<SetStateAction<boolean>>;
}

export const SignupForm = ({ setIsLogin }: SignupFormProps) => {
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
    reset,
  } = useForm<SignupFormData>({
    resolver: yupResolver(signupSchema),
  });

  const onSubmit = async (data: SignupFormData) => {
    try {
      const response = await apiClient.signup(data.email, data.password, data.name);
      toast.success(response.message || "Account created successfully!");
      reset();
      setIsLogin(true); // Switch to login view
    } catch (err: any) {
      let errorMessage = err.message || "An error occurred";
      if (err.message.includes("value is not a valid email address")) {
        errorMessage = "Please enter a valid email address (e.g., user@domain.com)";
      } else if (err.message.includes("Name")) {
        errorMessage = err.message;
      }
      toast.error(errorMessage);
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
      />
      <Button type="submit" className="w-full" disabled={isSubmitting}>
        {isSubmitting ? "Signing Up..." : "Sign Up"}
      </Button>
    </form>
  );
};