import { ToastContainer, toast, Slide } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import { useTheme } from "@override/hooks/useTheme";

export const Toaster = () => {
  const { theme = "system" } = useTheme?.() || {};

  return (
    <ToastContainer
      position="bottom-right"
      autoClose={4000}
      hideProgressBar={false}
      newestOnTop={false}
      closeOnClick
      draggable
      pauseOnHover
      transition={Slide}
      theme={theme === "dark" ? "dark" : "light"}
      className="toaster group"
      toastClassName="group toast bg-background text-foreground border border-border shadow-lg rounded-lg px-4 py-3 flex items-start text-sm text-muted-foreground"
    />
  );
};

export { toast };
