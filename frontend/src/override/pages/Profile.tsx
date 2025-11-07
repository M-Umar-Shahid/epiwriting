import { useEffect, useState } from 'react';
import { useAuth } from '@chainlit/react-client';
import { LogOut, KeyRound, User, ArrowLeft } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import api from '@/override/api/apiClient';
import { toast } from '@/override/components/ui/toaster';
import Loader from '@/override/components/ui/Loader';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { TextField } from '@/override/components/ui/textfield';
import {
  CHANGE_PASSWORD_ENDPOINT,
  GET_USER_PROFILE
} from '@/override/lib/constants';

interface PasswordForm {
  // currentPassword: string;
  newPassword: string;
  confirmPassword: string;
}

interface UserProfile {
  name: string;
  email: string;
  role?: string;
}

const ProfilePage = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [profileLoading, setProfileLoading] = useState(true);
  const [profile, setProfile] = useState<UserProfile>({
    name: '',
    email: '',
    role: ''
  });

  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors }
  } = useForm<PasswordForm>();

  // Fetch user profile details
  useEffect(() => {
    const fetchProfile = async () => {
      try {
        if (!user?.identifier) return;
        const response = await api.get<UserProfile>(
          `${GET_USER_PROFILE}?identifier=${encodeURIComponent(user.identifier)}`
        );
        setProfile(response);
      } catch (error) {
        toast.error('Failed to load profile information');
      } finally {
        setProfileLoading(false);
      }
    };

    if (user?.identifier) fetchProfile();
  }, [user?.identifier]);

  const handleLogout = () => logout(true);
  const handleBack = () => navigate('/');

  const onSubmit = async (data: PasswordForm) => {
    if (data.newPassword !== data.confirmPassword) {
      toast.error('Passwords do not match!');
      return;
    }

    try {
      setLoading(true);
      await api.put(CHANGE_PASSWORD_ENDPOINT, {
        email: user?.identifier,
        // currentPassword: data.currentPassword,
        newPassword: data.newPassword
      });
      toast.success('Password updated successfully!');
      reset();
    } catch (err: any) {
      const errorMessage =
        err.response?.data?.detail || err.message || 'Something went wrong';
      toast.error(errorMessage);
    } finally {
      setLoading(false);
    }
  };

  if (profileLoading || !user) {
    return <Loader message="Loading your profile..." />;
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-background via-primary/5 to-accent/5 dark:via-primary/10 dark:to-accent/10">
      {/* Header */}
      <header className="border-b bg-card/50 backdrop-blur-sm sticky top-0 z-10">
        <div className="container mx-auto px-4 py-4 flex items-center justify-between">
          <Button
            variant="ghost"
            size="sm"
            onClick={handleBack}
            className="hover:bg-primary hover:text-primary-foreground flex items-center gap-2"
          >
            <ArrowLeft className="w-4 h-4" />
            Back
          </Button>

          {/* Centered title */}
          <h1 className="text-2xl font-bold text-primary absolute left-1/2 transform -translate-x-1/2">
            Profile
          </h1>

          <Button
            variant="ghost"
            onClick={handleLogout}
            size="sm"
            className="hover:bg-primary hover:text-primary-foreground"
          >
            <LogOut className="w-4 h-4 mr-2" />
            Logout
          </Button>
        </div>
      </header>

      {/* Main */}
      <main className="container mx-auto px-4 py-10 max-w-2xl space-y-10">
        {/* Profile Info */}
        <Card className="p-6 shadow-md border bg-card/60 backdrop-blur-sm">
          <div className="flex items-center gap-4 mb-6">
            <div className="w-14 h-14 rounded-full bg-primary/10 flex items-center justify-center">
              <User className="w-8 h-8 text-primary" />
            </div>
            <div>
              <h2 className="text-xl font-semibold text-foreground">
                {profile?.name}
              </h2>
              <p className="text-sm text-muted-foreground">{profile?.email}</p>
              {profile?.role && (
                <p className="text-xs text-primary mt-1 capitalize">
                  {profile.role}
                </p>
              )}
            </div>
          </div>
        </Card>

        {/* Change Password */}
        <Card className="p-6 shadow-md border bg-card/60 backdrop-blur-sm">
          <div className="flex items-center gap-3 mb-5">
            <KeyRound className="text-primary" />
            <h3 className="text-lg font-medium">Change Password</h3>
          </div>

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <TextField
              id="newPassword"
              label="New Password"
              type="password"
              placeholder="Enter new password"
              register={register('newPassword', {
                required: 'New password is required',
                validate: {
                  minLength: (text) =>
                    text.length >= 8 ||
                    'Password must be at least 8 characters long',
                  hasUppercase: (text) =>
                    /[A-Z]/.test(text) ||
                    'Password must contain at least one uppercase letter',
                  hasLowercase: (text) =>
                    /[a-z]/.test(text) ||
                    'Password must contain at least one lowercase letter',
                  hasDigit: (text) =>
                    /\d/.test(text) ||
                    'Password must contain at least one digit',
                  hasSpecialChar: (text) =>
                    /[!@#$%^&*()_+]/.test(text) ||
                    'Password must contain at least one special character (!@#$%^&*()_+)'
                }
              })}
              error={errors.newPassword}
              showPasswordToggle
            />

            <TextField
              id="confirmPassword"
              label="Confirm New Password"
              type="password"
              placeholder="Confirm new password"
              register={register('confirmPassword', {
                required: 'Please confirm your password',
                validate: (value) =>
                  value === watch('newPassword') || 'Passwords do not match'
              })}
              error={errors.confirmPassword}
              showPasswordToggle
            />

            <Button
              type="submit"
              disabled={loading}
              className="w-full bg-primary text-white hover:bg-primary/90"
            >
              {loading ? 'Updating...' : 'Update Password'}
            </Button>
          </form>
        </Card>
      </main>
    </div>
  );
};

export default ProfilePage;
