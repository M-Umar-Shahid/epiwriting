import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import api from '@/override/api/apiClient';
import {
  ADMIN_DISEASE_BY_ID_ENDPOINT,
  ADMIN_UPDATE_SYSTEM_PROMPT_ENDPOINT
} from '@/override/lib/constants';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { Loader2, ArrowLeft } from 'lucide-react';
import { IAdminDisease } from '@/override/types/disease';
import { toast } from '@/override/components/ui/toaster';

export default function DiseaseDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [disease, setDisease] = useState<IAdminDisease | null>(null);
  const [prompt, setPrompt] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const fetchDisease = async () => {
      try {
        const data = await api.get<IAdminDisease>(
          ADMIN_DISEASE_BY_ID_ENDPOINT.replace(':id', id!)
        );

        setDisease(data);
        setPrompt(data.systemPrompt || '');
      } catch (err) {
        console.error('Failed to fetch disease:', err);
        toast.error('Failed to load disease details.');
      } finally {
        setLoading(false);
      }
    };
    fetchDisease();
  }, [id]);

  const handleSave = async () => {
    setSaving(true);
    try {
      await api.put(ADMIN_UPDATE_SYSTEM_PROMPT_ENDPOINT.replace(':id', id!), {
        systemPrompt: prompt
      });

      toast.success('System prompt updated!');
      navigate('/admin/diseases');
    } catch (err) {
      toast.error('Failed to update system prompt');
      console.error(err);
    } finally {
      setSaving(false);
    }
  };

  if (loading)
    return (
      <div className="flex justify-center items-center min-h-screen">
        <Loader2 className="animate-spin w-8 h-8 text-primary" />
      </div>
    );

  if (!disease)
    return (
      <div className="text-center text-red-500 py-20">Disease not found.</div>
    );

  return (
    <div className="p-8 min-h-screen bg-background text-foreground transition-colors duration-300">
      <div className="max-w-2xl mx-auto space-y-6">
        <header className="border-b bg-card/50 backdrop-blur-sm">
          <div className="container mx-auto px-4 py-4">
            <Button
              variant="ghost"
              onClick={() => navigate('/admin/diseases')}
              size="sm"
              className="hover:bg-primary hover:text-primary-foreground"
            >
              <ArrowLeft className="w-4 h-4 mr-2" />
              Back to Diseases
            </Button>
          </div>
        </header>

        <h1 className="text-3xl font-bold">{disease.name}</h1>

        <div className="space-y-2">
          <label className="block text-sm font-medium text-muted-foreground">
            System Prompt
          </label>
          <Textarea
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Enter or update system prompt for this disease..."
            className="min-h-[320px] resize-y"
          />
        </div>

        <div className="flex gap-3 pt-4">
          <Button onClick={handleSave} disabled={saving} className="w-fit px-6">
            {saving ? (
              <>
                <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                Saving...
              </>
            ) : (
              'Save'
            )}
          </Button>

          <Button
            variant="outline"
            onClick={() => navigate('/admin/diseases')}
            className="w-fit px-6 border-red-500 text-red-500 hover:bg-red-500 hover:text-white transition-colors duration-200"
          >
            Cancel
          </Button>
        </div>
      </div>
    </div>
  );
}
