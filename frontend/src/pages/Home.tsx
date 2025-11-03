import Page from 'pages/Page';
import { useEffect } from 'react';
import { useAuth } from '@chainlit/react-client';
import Chat from '@/components/chat';
import { useGetUserSubscriptions } from '@/override/hooks/useGetUserSubscriptions';
import { useNavigate } from 'react-router-dom';

export default function Home() {
  const { user } = useAuth();
  const subscriptions = useGetUserSubscriptions(user?.identifier);
  const navigate = useNavigate();

  useEffect(() => {
    if (subscriptions && subscriptions.length === 0) {
      navigate('/dashboard', { replace: true });
    }
  }, [subscriptions, navigate]);

  return (
    <Page>
      <Chat />
    </Page>
  );
}
