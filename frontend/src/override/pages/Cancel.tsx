import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { XCircle, ArrowLeft, RotateCcw } from 'lucide-react';

export default function Cancel() {
  const navigate = useNavigate();
  const [countdown, setCountdown] = useState(5);

  useEffect(() => {
    if (countdown === 0) {
      navigate('/dashboard');
      return;
    }

    const timer = setTimeout(() => {
      setCountdown(countdown - 1);
    }, 1000);

    return () => clearTimeout(timer);
  }, [countdown, navigate]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-background via-destructive/5 to-muted/30">
      <Card className="max-w-md w-full mx-4 text-center p-8 shadow-xl border-2 border-destructive/20 bg-card">
        {/* Error Icon */}
        <div className="mb-6">
          <XCircle className="text-destructive w-20 h-20 mx-auto mb-4" />
          <div className="w-16 h-1 bg-gradient-to-r from-transparent via-destructive to-transparent opacity-50 mx-auto rounded-full" />
        </div>

        {/* Main Content */}
        <h1 className="text-3xl font-bold text-foreground mb-3">
          Payment Cancelled
        </h1>

        <p className="text-muted-foreground mb-6 leading-relaxed">
          Your payment was not completed. Don't worry - you haven't been
          charged. If you encountered any issues or changed your mind, you can
          try again whenever you're ready.
        </p>

        {/* Countdown */}
        <div className="mb-6 p-4 rounded-lg bg-muted/30 border">
          <p className="text-sm text-foreground mb-2">
            Returning to dashboard in{' '}
            <span className="font-bold text-lg text-destructive">
              {countdown}
            </span>{' '}
            seconds...
          </p>
          <div className="w-full bg-muted rounded-full h-2">
            <div
              className="bg-destructive h-2 rounded-full transition-all duration-1000 ease-linear"
              style={{ width: `${(countdown / 8) * 100}%` }}
            />
          </div>
        </div>

        {/* Action Buttons */}
        <div className="flex flex-col gap-3">
          <Button
            onClick={() => navigate('/dashboard')}
            variant="outline"
            className="w-full hover:bg-primary hover:text-primary-foreground"
          >
            <ArrowLeft className="mr-2 w-4 h-4" />
            Back to Dashboard
          </Button>
        </div>
      </Card>
    </div>
  );
}
