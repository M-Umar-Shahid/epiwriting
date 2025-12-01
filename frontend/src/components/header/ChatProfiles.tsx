import { useContext, useEffect, useState } from 'react';

import {
  ChainlitContext,
  useChatInteract,
  useChatMessages,
  useChatSession,
  useConfig
} from '@chainlit/react-client';

import { Markdown } from '@/components/Markdown';
import {
  HoverCard,
  HoverCardContent,
  HoverCardTrigger
} from '@/components/ui/hover-card';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue
} from '@/components/ui/select';

import { NewChatDialog } from './NewChat';

interface Props {
  navigate?: (to: string) => void;
}

export default function ChatProfiles({ navigate }: Props) {
  const apiClient = useContext(ChainlitContext);
  const { config } = useConfig();
  const { chatProfile, setChatProfile } = useChatSession();
  const { firstInteraction } = useChatMessages();
  const { clear } = useChatInteract();
  const [newChatProfile, setNewChatProfile] = useState<string | null>(null);
  const [openDialog, setOpenDialog] = useState(false);

  // Early return check: only hide if there are no profiles
  if (!config?.chatProfiles?.length) {
    return null;
  }

  // Handle case when no profile is selected or when selected profile doesn't match sessionStorage
  useEffect(() => {
    if (!config?.chatProfiles?.length) return;

    // Check sessionStorage for selected disease name
    const selectedDiseaseName = sessionStorage.getItem('selectedDiseaseName');

    if (selectedDiseaseName) {
      const profileToSelect = config.chatProfiles.find(
        (profile) => profile.name === selectedDiseaseName
      );

      // If we found the profile and it's not currently selected, select it
      if (profileToSelect && chatProfile !== profileToSelect.name) {
        setChatProfile(profileToSelect.name);
      }
      // If profile not found, sessionStorage will be cleared by App.tsx
    } else if (!chatProfile) {
      // No selected disease in sessionStorage and no profile selected
      setChatProfile(config.chatProfiles[0].name);
    }
  }, [chatProfile, config?.chatProfiles, setChatProfile]);

  // Handle case when selected profile becomes invalid
  useEffect(() => {
    if (chatProfile) {
      const profileExists = config.chatProfiles.some(
        (profile) => profile.name === chatProfile
      );
      if (!profileExists) {
        setChatProfile(config.chatProfiles[0].name);
      }
    }
  }, [chatProfile, config.chatProfiles, setChatProfile]);

  const handleClose = () => {
    setOpenDialog(false);
    setNewChatProfile(null);
    navigate?.('/');
  };

  const handleConfirm = (profile: string) => {
    setChatProfile(profile);
    setNewChatProfile(null);
    clear();
    handleClose();
  };

  const allowHtml = config?.features?.unsafe_allow_html;
  const latex = config?.features?.latex;

  // Sort profiles so the selected one appears first
  // Check both chatProfile and sessionStorage for the selected disease
  const selectedDiseaseName =
    sessionStorage.getItem('selectedDiseaseName') || chatProfile;
  const sortedProfiles = config?.chatProfiles
    ? [...config.chatProfiles].sort((a, b) => {
        if (selectedDiseaseName) {
          if (a.name === selectedDiseaseName) return -1;
          if (b.name === selectedDiseaseName) return 1;
        } else if (chatProfile) {
          if (a.name === chatProfile) return -1;
          if (b.name === chatProfile) return 1;
        }
        return 0;
      })
    : [];

  return (
    <div className="relative">
      <Select
        value={chatProfile || ''}
        onValueChange={(value) => {
          setNewChatProfile(value);
          if (firstInteraction) {
            setOpenDialog(true);
          } else {
            handleConfirm(value);
          }
        }}
      >
        <SelectTrigger
          id="chat-profiles"
          className="w-fit border-none bg-transparent text-muted-foreground font-semibold text-lg hover:bg-accent"
        >
          <SelectValue placeholder="Select profile" />
        </SelectTrigger>
        <SelectContent>
          {sortedProfiles.map((profile) => {
            const icon = profile.icon?.includes('/public')
              ? apiClient.buildEndpoint(profile.icon)
              : profile.icon;

            return (
              <HoverCard openDelay={0} closeDelay={0} key={profile.name}>
                <HoverCardTrigger asChild>
                  <SelectItem
                    data-test={`select-item:${profile.name}`}
                    value={profile.name}
                    className="cursor-pointer"
                  >
                    <div className="flex items-center gap-2">
                      {icon && (
                        <img
                          src={icon}
                          alt={profile.name}
                          className="w-6 h-6 rounded-md object-cover"
                        />
                      )}
                      <span>{profile.name}</span>
                    </div>
                  </SelectItem>
                </HoverCardTrigger>
                <HoverCardContent
                  side="right"
                  id="chat-profile-description"
                  align="start"
                  className="w-80 overflow-visible"
                  sideOffset={10}
                >
                  <Markdown allowHtml={allowHtml} latex={latex}>
                    {profile.markdown_description}
                  </Markdown>
                </HoverCardContent>
              </HoverCard>
            );
          })}
        </SelectContent>
      </Select>
      <NewChatDialog
        open={openDialog}
        handleClose={handleClose}
        handleConfirm={() => newChatProfile && handleConfirm(newChatProfile)}
      />
    </div>
  );
}
