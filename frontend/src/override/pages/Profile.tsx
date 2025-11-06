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
import { CHANGE_PASSWORD_ENDPOINT } from '@/override/lib/constants';

interface PasswordForm {
  currentPassword: string;
  newPassword: string;
  confirmPassword: string;
}

const ProfilePage = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [profileLoading, setProfileLoading] = useState(true);

  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors }
  } = useForm<PasswordForm>();

  useEffect(() => {
    const delay = setTimeout(() => setProfileLoading(false), 500);
    return () => clearTimeout(delay);
  }, []);

  const handleLogout = () => logout(true);
  const handleBack = () => navigate('/');

  const onSubmit = async (data: PasswordForm) => {
    if (data.newPassword !== data.confirmPassword) {
      toast.error('Passwords do not match!');
      return;
    }

    try {
      setLoading(true);
      console.log(user?.identifier, data.currentPassword, data.newPassword);

      await api.put(CHANGE_PASSWORD_ENDPOINT, {
        email: user?.identifier,
        currentPassword: data.currentPassword,
        newPassword: data.newPassword
      });
      toast.success('Password updated successfully!');
      reset();
    } catch (err: any) {
      console.error(err);
      toast.error(err.response?.data?.message || "Something went Wong");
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
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="sm"
              onClick={handleBack}
              className="hover:bg-muted hover:text-primary"
            >
              <ArrowLeft className="w-4 h-4 mr-1" />
              Back
            </Button>
            <h1 className="text-2xl font-bold text-primary">Profile</h1>
          </div>

          <Button
            variant="destructive"
            onClick={handleLogout}
            size="sm"
            className="bg-red-500 text-white hover:bg-red-600"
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
                {user?.identifier}
              </h2>
              {user?.metadata?.role && (
                <p className="text-xs text-primary mt-1 capitalize">
                  {user.metadata.role}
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
              id="currentPassword"
              label="Current Password"
              type="password"
              placeholder="Enter current password"
              register={register('currentPassword', { required: 'Required' })}
              error={errors.currentPassword}
              showPasswordToggle
            />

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
                    /\d/.test(text) || 'Password must contain at least one digit',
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
