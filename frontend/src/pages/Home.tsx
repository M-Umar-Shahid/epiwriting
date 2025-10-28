import Page from "pages/Page";
import { useEffect } from "react";
import { useAuth } from "@chainlit/react-client";
import Chat from "@/components/chat";
import { useCheckSubscription } from "@/override/hooks/useCheckSubscription";
import { useNavigate } from "react-router-dom";
import Loader from "@/override/components/ui/Loader";
import { useDelayedLoader } from "@/override/hooks/useDelayedLoader";

export default function Home() {
  const { user } = useAuth();
  const hasSubscription = useCheckSubscription(user?.identifier);
  const navigate = useNavigate();
  const showLoader = useDelayedLoader(hasSubscription !== null);

  useEffect(() => {
    if (hasSubscription === false) {
      navigate("/dashboard", { replace: true });
    }
  }, [hasSubscription, navigate]);

  if (showLoader) {
    return <Loader message="Loading your dashboard..." />;
  }
  
  return (
    <Page>
      <Chat />
    </Page>
  );
}
