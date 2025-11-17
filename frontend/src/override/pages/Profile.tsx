import { useEffect, useState } from 'react';
import { useAuth } from '@chainlit/react-client';
import { LogOut, KeyRound, User, ArrowLeft, Edit3 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import api from '@/override/api/apiClient';
import { toast } from '@/override/components/ui/toaster';
import Loader from '@/override/components/ui/Loader';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { TextField } from '@/override/components/ui/textfield';
import { USER_PROFILE } from '@/override/lib/constants';

interface ProfileForm {
  newName: string;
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
  } = useForm<ProfileForm>();

  useEffect(() => {
    const fetchProfile = async () => {
      try {
        if (!user?.identifier) return;
        const response = await api.get<UserProfile>(
          USER_PROFILE.replace(':identifier', encodeURIComponent(user.identifier))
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

  // ✅ Handle profile update (name + password)
  const onSubmit = async (data: ProfileForm) => {
    // Validate password fields (if user entered one)
    if (data.newPassword && data.newPassword !== data.confirmPassword) {
      toast.error('Passwords do not match!');
      return;
    }

    try {
      setLoading(true);

      await api.put(
        USER_PROFILE.replace(':identifier', encodeURIComponent(user!.identifier)),
        {
          newName: data.newName || undefined,
          newPassword: data.newPassword || undefined
        }
      );
      

      toast.success('Profile updated successfully!');

      // Update displayed name immediately
      if (data.newName) {
        setProfile((prev) => ({ ...prev, name: data.newName }));
      }

      // Reset only password fields
      reset({ newPassword: '', confirmPassword: '' });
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
        {/* Profile Info + Edit */}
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

        {/* Update Form (Name + Password) */}
        <Card className="p-6 shadow-md border bg-card/60 backdrop-blur-sm">
          <div className="flex items-center gap-3 mb-5">
            <Edit3 className="text-primary" />
            <h3 className="text-lg font-medium">Update Profile</h3>
          </div>

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            {/* Name */}
            <TextField
              id="newName"
              label="Name"
              type="text"
              placeholder="Enter new name"
              register={register('newName')}
            />

            {/* Password */}
            <TextField
              id="newPassword"
              label="New Password"
              type="password"
              placeholder="Enter new password (optional)"
              register={register('newPassword', {
                validate: (text) => {
                  if (!text) return true;
                  if (text.length < 8)
                    return 'Password must be at least 8 characters long';
                  if (!/[A-Z]/.test(text))
                    return 'Password must contain at least one uppercase letter';
                  if (!/[a-z]/.test(text))
                    return 'Password must contain at least one lowercase letter';
                  if (!/\d/.test(text))
                    return 'Password must contain at least one digit';
                  if (!/[!@#$%^&*()_+]/.test(text))
                    return 'Password must contain at least one special character';
                  return true;
                }
              })}
              error={errors.newPassword}
              showPasswordToggle
            />

            {/* Confirm Password */}
            <TextField
              id="confirmPassword"
              label="Confirm Password"
              type="password"
              placeholder="Confirm new password"
              register={register('confirmPassword', {
                validate: (value) =>
                  !watch('newPassword') ||
                  value === watch('newPassword') ||
                  'Passwords do not match'
              })}
              error={errors.confirmPassword}
              showPasswordToggle
            />

            <Button
              type="submit"
              disabled={loading}
              className="w-full bg-primary text-white hover:bg-primary/90"
            >
              {loading ? 'Updating...' : 'Save Changes'}
            </Button>
          </form>
        </Card>
      </main>
    </div>
  );
};

export default ProfilePage;
