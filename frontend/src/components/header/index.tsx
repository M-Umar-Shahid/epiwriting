import { memo } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';

import { useAudio, useAuth, useConfig } from '@chainlit/react-client';

import AudioPresence from '@/components/AudioPresence';
import ButtonLink from '@/components/ButtonLink';
import { Button } from '@/components/ui/button';
import { useSidebar } from '@/components/ui/sidebar';

import ApiKeys from './ApiKeys';
import ChatProfiles from './ChatProfiles';
import NewChatButton from './NewChat';
import ShareButton from './Share';
import SidebarTrigger from './SidebarTrigger';
// TEMPORARILY DISABLED: Theme toggle import
// import { ThemeToggle } from './ThemeToggle';
import UserNav from './UserNav';

interface HeaderLink {
  name: string;
  icon_url: string;
  url: string;
  display_name?: string;
  target?: '_blank' | '_self' | '_parent' | '_top';
}

const Header = memo(() => {
  const { audioConnection } = useAudio();
  const navigate = useNavigate();
  const location = useLocation();
  const { data } = useAuth();
  const { config } = useConfig();
  const { open, openMobile, isMobile } = useSidebar();

  const sidebarOpen = isMobile ? openMobile : open;

  const historyEnabled = data?.requireLogin && config?.dataPersistence;

  const links = (config?.ui?.header_links || []) as HeaderLink[];

  // Show back button when on chat pages (home or thread pages)
  const showBackButton =
    location.pathname === '/' || location.pathname.startsWith('/thread');

  return (
    <div
      className="p-3 flex h-[60px] items-center justify-between gap-2 relative"
      id="header"
    >
      <div className="flex items-center gap-2">
        {showBackButton && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate('/dashboard')}
            className="hover:bg-primary hover:text-primary-foreground text-base"
            title="Back to Dashboard"
          >
            <ArrowLeft className="w-5 h-5 mr-2" />
            Back
          </Button>
        )}
        {historyEnabled ? !sidebarOpen ? <SidebarTrigger /> : null : null}
        {historyEnabled ? (
          !sidebarOpen ? (
            <NewChatButton navigate={navigate} />
          ) : null
        ) : (
          <NewChatButton navigate={navigate} />
        )}

        <ChatProfiles navigate={navigate} />
      </div>

      <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2">
        {audioConnection === 'on' ? (
          <AudioPresence
            type="server"
            height={35}
            width={70}
            barCount={4}
            barSpacing={2}
          />
        ) : null}
      </div>

      <div />
      <div className="flex items-center gap-1">
        <ShareButton />
        <ApiKeys />
        {links &&
          links.map((link, index) => (
            <ButtonLink
              key={`${link.name}-${link.url}-${index}`}
              name={link.name}
              displayName={link.display_name}
              iconUrl={link.icon_url}
              url={link.url}
              target={link.target}
            />
          ))}
        {/* TEMPORARILY DISABLED: Theme toggle button hidden */}
        {/* TODO: Re-enable by uncommenting <ThemeToggle /> when dark theme support is needed */}
        {/* <ThemeToggle /> */}
        <UserNav />
      </div>
    </div>
  );
});

export { Header };
