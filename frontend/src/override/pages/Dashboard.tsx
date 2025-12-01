import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, LogOut } from 'lucide-react';
import { useAuth } from '@chainlit/react-client';

import api from '@/override/api/apiClient';
import Loader from '@/override/components/ui/Loader';
import CancelSubscriptionDialog from '@/override/components/CancelSubscriptionDialougue';
import { useUserLocationCurrency } from '@/override/hooks/useUserLocationCurrency';
import { useDelayedLoader } from '@/override/hooks/useDelayedLoader';

import {
  DISEASES_ENDPOINT,
  STRIPE_USER_SUBSCRIPTIONS
} from '@/override/lib/constants';
import { IDisease } from '@/override/types/disease';
import { ISubscription } from '@/override/types/plan';
import { Interval, Currency } from '@/override/types/enums';

import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { toast } from '@/override/components/ui/toaster';

// ---------------------------------------------------------------

const Dashboard = () => {
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState<string>('All');
  const [diseases, setDiseases] = useState<IDisease[]>([]);
  const [subscriptions, setSubscriptions] = useState<ISubscription[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>('');
  const [dialogOpen, setDialogOpen] = useState(false);
  const [selectedDiseaseId, setSelectedDiseaseId] = useState<string>('');

  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const { currency, loading: locationLoading } = useUserLocationCurrency();
  const isDataLoaded = !loading && !locationLoading && !error;
  const showLoader = useDelayedLoader(isDataLoaded, 1000);

  // ---------------------------------------------------------------
  // Categories
  const categories = [
    'All',
    'Chronic',
    'Infectious',
    'Mental Health',
    'Autoimmune',
    'Cancer'
  ];

  useEffect(() => {
    const fetchDiseases = async () => {
      try {
        const data = await api.get<IDisease[]>(DISEASES_ENDPOINT);
        setDiseases(data);
      } catch (err: any) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };
    fetchDiseases();
  }, []);

  useEffect(() => {
    const fetchSubscriptions = async () => {
      if (!user?.identifier) return;
      try {
        const data = await api.get<ISubscription[]>(
          `${STRIPE_USER_SUBSCRIPTIONS}?email=${encodeURIComponent(
            user.identifier
          )}`
        );
        setSubscriptions(data);
      } catch (err: any) {
        console.error('Failed to fetch subscriptions:', err);
      }
    };
    fetchSubscriptions();
  }, [user]);

  const handleLogout = () => logout(true);
  const openCancelDialog = (diseaseId: string) => {
    setSelectedDiseaseId(diseaseId);
    setDialogOpen(true);
  };

  const getSubscription = (diseaseId: string) =>
    subscriptions.find((sub) => sub.diseaseId === diseaseId);

  const filteredDiseases = diseases.filter((disease) => {
    const matchesSearch = disease.name
      .toLowerCase()
      .includes(searchQuery.toLowerCase());
    const matchesCategory =
      selectedCategory === 'All' || disease.category === selectedCategory;
    return matchesSearch && matchesCategory;
  });

  if (showLoader) return <Loader message="Detecting your region..." />;

  if (error)
    return (
      <div className="min-h-screen flex items-center justify-center">
        <p className="text-destructive text-lg">Error: {error}</p>
      </div>
    );

  // ---------------------------------------------------------------
  // UI Helpers

  const cardClasses = (status?: string) => {
    switch (status) {
      case 'cancelled_active':
      case 'active':
      case 'renewing_soon':
        return 'bg-green-50 dark:bg-green-900/20 border-green-200 dark:border-green-700';
      default:
        return 'bg-gray-100 dark:bg-gray-900 border-gray-300 dark:border-gray-700';
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-background via-primary/5 to-accent/5 dark:via-primary/10 dark:to-accent/10">
      {/* Header */}
      <header className="border-b bg-card/50 backdrop-blur-sm sticky top-0 z-10">
        <div className="container mx-auto px-4 py-4 flex items-center justify-between">
          <h1 className="text-2xl font-bold text-primary">Epiwriting</h1>

          <div className="flex items-center gap-2">
            {/* Show Manage Chatbots only for admin */}
            {user?.metadata.role === 'admin' && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => navigate('/admin/diseases')}
                className="hover:bg-primary hover:text-primary-foreground"
              >
                Manage Diseases
              </Button>
            )}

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
        </div>
      </header>

      {/* Main */}
      <main className="container mx-auto px-4 py-8">
        {/* Filters */}
        <section className="mb-8 space-y-4">
          <div>
            <h2 className="text-3xl font-bold mb-2">
              Select Your Research Focus
            </h2>
            <p className="text-muted-foreground">
              Choose a disease area to access AI-powered insights from
              real-world health data.
            </p>
          </div>

          <div className="relative">
            <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 text-muted-foreground w-5 h-5" />
            <Input
              placeholder="Search diseases..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-10"
            />
          </div>

          <div className="flex gap-2 flex-wrap">
            {categories.map((category) => (
              <Badge
                key={category}
                variant={selectedCategory === category ? 'default' : 'outline'}
                className="cursor-pointer"
                onClick={() => setSelectedCategory(category)}
              >
                {category}
              </Badge>
            ))}
          </div>
        </section>

        {/* Cancel Dialog */}
        {selectedDiseaseId && (
          <CancelSubscriptionDialog
            open={dialogOpen}
            onOpenChange={setDialogOpen}
            diseaseId={selectedDiseaseId}
            userEmail={user?.identifier || ''}
            onCancelled={(diseaseId) => {
              toast.success(
                'Your subscription will end after this billing period.'
              );
              setSubscriptions((prev) =>
                prev.map((sub) =>
                  sub.diseaseId === diseaseId
                    ? { ...sub, status: 'cancelled_active' }
                    : sub
                )
              );
            }}
          />
        )}

        {/* Disease Cards */}
        <section className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filteredDiseases.map((disease) => {
            const monthlyPlan =
              disease.plans.find(
                (p) => p.interval === Interval.MONTH && p.intervalCount === 1
              ) || disease.plans[0];

            const currencySymbol = currency === Currency.BRL ? 'R$' : '$';
            const monthlyPrice = monthlyPlan?.price?.[currency]?.price
              ? parseFloat(monthlyPlan.price[currency].price)
              : 0;

            const subscription = getSubscription(disease.id);
            const status = subscription?.status || 'inactive';

            // Card click behavior
            const handleCardClick = () => {
              if (
                ['active', 'cancelled_active', 'renewing_soon'].includes(status)
              ) {
                // Store selected disease name in sessionStorage
                sessionStorage.setItem('selectedDiseaseName', disease.name);
                navigate(`/`);
              } else {
                navigate(`/plans/${disease.id}`);
              }
            };

            return (
              <Card
                key={disease.id}
                onClick={handleCardClick}
                className={`group p-6 space-y-4 transition-all duration-300 border ${cardClasses(
                  status
                )} hover:shadow-md hover:scale-[1.02] cursor-pointer`}
              >
                {/* Header */}
                <div className="flex items-start justify-between">
                  <h3 className="text-xl font-semibold group-hover:text-primary transition-colors">
                    {disease.name}
                  </h3>

                  {status === 'active' && (
                    <Badge
                      onClick={(e) => {
                        e.stopPropagation();
                        openCancelDialog(disease.id);
                      }}
                      className="bg-red-500 hover:bg-red-600 hover:scale-105 text-white cursor-pointer"
                    >
                      Cancel
                    </Badge>
                  )}

                  {status === 'cancelled_active' && (
                    <Badge
                      variant="outline"
                      className="text-yellow-600 border-yellow-400 dark:text-yellow-400"
                    >
                      Ends on{' '}
                      {subscription?.currentPeriodEnd
                        ? new Date(
                            subscription.currentPeriodEnd
                          ).toLocaleDateString()
                        : '—'}
                    </Badge>
                  )}
                </div>

                {/* Description */}
                <p className="text-sm text-muted-foreground truncate">
                  {disease.description}
                </p>

                {/* Footer */}
                <div className="space-y-3 pt-2">
                  <div className="flex items-center justify-between">
                    <Badge variant="outline">{disease.category}</Badge>
                    <div className="text-right">
                      <div className="text-sm text-muted-foreground">
                        Starting at
                      </div>
                      <div className="text-lg font-bold text-primary">
                        {currencySymbol}
                        {monthlyPrice.toFixed(2)}/mo
                      </div>
                    </div>
                  </div>

                  <Button
                    variant="ghost"
                    size="sm"
                    className="w-full group-hover:bg-primary group-hover:text-primary-foreground"
                    onClick={(e) => {
                      e.stopPropagation();
                      if (
                        status === 'active' ||
                        status === 'cancelled_active' ||
                        status === 'renewing_soon'
                      ) {
                        // Store selected disease name in sessionStorage
                        sessionStorage.setItem(
                          'selectedDiseaseName',
                          disease.name
                        );
                        navigate(`/`);
                      } else {
                        navigate(`/plans/${disease.id}`);
                      }
                    }}
                  >
                    {status === 'active' || status === 'cancelled_active'
                      ? 'Open Chat →'
                      : 'View Plans →'}
                  </Button>
                </div>
              </Card>
            );
          })}
        </section>

        {/* Empty State */}
        {filteredDiseases.length === 0 && (
          <div className="text-center py-12">
            <p className="text-muted-foreground text-lg">
              No diseases found matching your search.
            </p>
          </div>
        )}
      </main>
    </div>
  );
};

export default Dashboard;
