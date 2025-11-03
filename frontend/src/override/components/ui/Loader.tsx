import Lottie from 'lottie-react';
import doctorAnimation from '@/override/assets/doctor.json';

interface LoaderProps {
  message?: string;
}

const Loader: React.FC<LoaderProps> = ({ message }) => {
  return (
    <div className="flex flex-col items-center justify-center min-h-screen">
      <Lottie animationData={doctorAnimation} loop className="w-56 h-56" />
      {message && (
        <p className="text-muted-foreground mt-4 text-lg font-medium">
          {message}
        </p>
      )}
    </div>
  );
};

export default Loader;
