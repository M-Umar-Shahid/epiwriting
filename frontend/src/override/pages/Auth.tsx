// import { useState } from "react";
// import { Card } from "@/components/ui/card";
// import { LoginForm } from "@/override/components/LoginForm";
// import { SignupForm } from "@override/components/ui/SignUpForm";

// const Auth = () => {
//   const [isLogin, setIsLogin] = useState(true);

//   return (
//     <div className="min-h-screen flex items-center justify-center from-primary/5 via-background to-accent/5 p-4">
//       <Card className="w-full max-w-md p-6 space-y-6">
//         <div className="space-y-2 text-center">
//           <h2 className="text-2xl font-bold">Epiwriting</h2>
//           <p className="text-sm text-muted-foreground">
//             {isLogin
//               ? "Access your AI research companion for health data analysis"
//               : "Join researchers transforming real-world health evidence into academic discoveries"}
//           </p>
//         </div>

//         {isLogin ? <LoginForm /> : <SignupForm setIsLogin={setIsLogin} />}

//         <div className="text-center text-sm">
//           <button
//             type="button"
//             onClick={() => setIsLogin(!isLogin)}
//             className="text-primary hover:underline"
//           >
//             {isLogin ? "Don't have an account? Sign up" : "Already have an account? Sign in"}
//           </button>
//         </div>
//       </Card>
//     </div>
//   );
// };

// export default Auth;