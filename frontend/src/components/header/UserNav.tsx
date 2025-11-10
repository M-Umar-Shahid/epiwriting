import capitalize from 'lodash/capitalize';
import { useAuth } from '@chainlit/react-client';
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Button } from '@/components/ui/button';
import { useNavigate } from 'react-router-dom';

export default function UserNav() {
  const { user } = useAuth();
  const navigate = useNavigate();

  if (!user) return null;

  const displayName = user?.display_name || user?.identifier;

  return (
    <Button
      id="user-nav-button"
      variant="ghost"
      className="relative h-8 w-8 rounded-full p-0"
      onClick={() => navigate('/profile')}
    >
      <Avatar className="h-8 w-8">
        <AvatarImage src={user?.metadata?.image} alt="user image" />
        <AvatarFallback className="bg-primary text-primary-foreground font-semibold">
          {capitalize(displayName[0])}
        </AvatarFallback>
      </Avatar>
    </Button>
  );
}
