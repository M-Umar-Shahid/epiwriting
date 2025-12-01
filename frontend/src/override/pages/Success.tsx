import { useEffect, useState } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { CheckCircle, ArrowRight } from 'lucide-react';
import { Card } from '@/components/ui/card';
import api from '@/override/api/apiClient';
import { IDisease } from '@/override/types/disease';
import { PLANS_ENDPOINT } from '@/override/lib/constants';

const Success = () => {
  const [searchParams] = useSearchParams();
  const sessionId = searchParams.get('session_id');
  const diseaseId = searchParams.get('disease_id');
  const navigate = useNavigate();
  const [countdown, setCountdown] = useState(5);
  const [diseaseName, setDiseaseName] = useState<string | null>(null);

  // Fetch disease name if diseaseId is present
  useEffect(() => {
    const fetchDiseaseName = async () => {
      if (diseaseId) {
        try {
          const disease: IDisease = await api.get<IDisease>(
            PLANS_ENDPOINT.replace(':diseaseId', diseaseId)
          );

          setDiseaseName(disease.name);
        } catch (error) {
          console.error('Failed to fetch disease name:', error);
        }
      }
    };
    fetchDiseaseName();
  }, [diseaseId]);

  useEffect(() => {
    if (countdown === 0) {
      // Store disease name in sessionStorage before navigating
      if (diseaseName) {
        sessionStorage.setItem('selectedDiseaseName', diseaseName);
      }
      navigate('/');
      return;
    }

    const timer = setTimeout(() => {
      setCountdown(countdown - 1);
    }, 1000);

    return () => clearTimeout(timer);
  }, [countdown, navigate, diseaseName]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-background via-primary/5 to-accent/5">
      <Card className="max-w-lg text-center p-8 shadow-xl border-2 border-primary/20 bg-card">
        <div className="mb-6">
          <CheckCircle className="text-primary w-24 h-24 mx-auto mb-4" />
          <div className="w-16 h-2 bg-gradient-to-r from-transparent via-primary to-transparent opacity-50 mx-auto rounded-full" />
        </div>

        <h1 className="text-4xl font-bold text-foreground mb-4">
          Payment Successful 🎉
        </h1>

        <p className="text-lg text-muted-foreground mb-6">
          Welcome to your research journey! Your subscription is now active.
        </p>

        <div className="mb-8 text-foreground">
          <p className="text-sm opacity-75">
            Redirecting to Chat Screen in{' '}
            <span className="font-bold text-lg text-primary">{countdown}</span>{' '}
            seconds...
          </p>
          <div className="w-full bg-muted rounded-full h-2 mt-2">
            <div
              className="bg-primary h-2 rounded-full transition-all duration-1000 ease-linear"
              style={{ width: `${(countdown / 5) * 100}%` }}
            />
          </div>
        </div>

        <div className="flex flex-col sm:flex-row gap-3 justify-center">
          <Button
            onClick={() => navigate('/dashboard')}
            variant="outline"
            className="flex-1 hover:bg-primary hover:text-primary-foreground"
          >
            Back to Dashboard
          </Button>
          <Button
            onClick={() => {
              // Store disease name in sessionStorage before navigating
              if (diseaseName) {
                sessionStorage.setItem('selectedDiseaseName', diseaseName);
              }
              navigate('/');
            }}
            className="flex-1"
          >
            Start Chatting
            <ArrowRight className="ml-2 w-4 h-4" />
          </Button>
        </div>
      </Card>
    </div>
  );
};

export default Success;
