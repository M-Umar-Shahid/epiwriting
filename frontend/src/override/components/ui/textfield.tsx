import { FieldError, UseFormRegisterReturn } from "react-hook-form";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

interface TextFieldProps {
  id: string;
  label: string;
  type: "text" | "email" | "password";
  placeholder: string;
  register: UseFormRegisterReturn;
  error?: FieldError;
}

export const TextField = ({ id, label, type, placeholder, register, error }: TextFieldProps) => {
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <Input id={id} type={type} placeholder={placeholder} {...register} />
      {error && <p className="text-red-500 text-sm">{error.message}</p>}
    </div>
  );
};