import { useNavigate } from "react-router-dom";
import { useEffect, useState } from "react";
import { IAdminDisease } from "@/override/types/disease";
import api from "@/override/api/apiClient";
import { ADMIN_DISEASE_BY_ID_ENDPOINT, ADMIN_DISEASES_ENDPOINT } from "@/override/lib/constants";
import { Button } from "@/components/ui/button";
import { Loader2, ArrowLeft } from "lucide-react";
import { toast } from "@/override/components/ui/toaster";
import { useAuth } from "@chainlit/react-client";

export default function DiseasesList() {
  const [diseases, setDiseases] = useState<IAdminDisease[]>([]);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();
  const { user } = useAuth();

  const ADMIN_EMAIL = "admin@admin.com"; 

  useEffect(() => {
    const fetchDiseases = async () => {
      try {
        const data = await api.get<IAdminDisease[]>(ADMIN_DISEASES_ENDPOINT);
        setDiseases(data);
      } catch (err) {
        console.error("Failed to fetch diseases:", err);
      } finally {
        setLoading(false);
      }
    };
    fetchDiseases();
  }, []);

  const handleToggleVisibility = async (id: string, current: boolean) => {
  try {
    await api.patch(ADMIN_DISEASE_BY_ID_ENDPOINT.replace(':id', id!), {
      isVisible: !current,
    });

    toast.success(`Visibility updated to ${!current ? "Visible" : "Hidden"}`);

    setDiseases((prev) =>
      prev.map((d) => (d.id === id ? { ...d, isVisible: !current } : d))
    );
  } catch (err) {
    toast.error("Failed to update visibility");
    console.error(err);
  }
};

  return (
    <div className="min-h-screen bg-background text-foreground transition-colors duration-300 mx-auto px-4 py-4">
      <div className="mx-auto max-w-5xl">
        <header className="border-b bg-card/50 backdrop-blur-sm">
          <div className="container py-2">
            <Button
              variant="ghost"
              onClick={() => navigate("/dashboard")}
              size="sm"
              className="hover:bg-primary hover:text-primary-foreground"
            >
              <ArrowLeft className="w-4 h-4 mr-2" />
              Back
            </Button>
          </div>
        </header>

        <div className="flex items-center justify-center mb-6 space-y-2">
          <h1 className="text-2xl font-semibold tracking-tight">All Diseases</h1>
        </div>

        {/* Table Section */}
        {loading ? (
          <div className="flex justify-center py-20">
            <Loader2 className="animate-spin w-8 h-8 text-primary" />
          </div>
        ) : diseases.length === 0 ? (
          <div className="text-center py-20 text-muted-foreground">
            No diseases found.
          </div>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-border shadow-sm">
            <table className="min-w-full border-collapse">
              <thead className="bg-muted/60">
                <tr>
                  <th className="text-left px-4 py-3 font-medium text-sm text-muted-foreground">
                    Name
                  </th>
                  <th className="text-left px-4 py-3 font-medium text-sm text-muted-foreground">
                    Category
                  </th>
                  <th className="text-left px-4 py-3 font-medium text-sm text-muted-foreground">
                    Visibility
                  </th>
                  <th className="text-left px-4 py-3 font-medium text-sm text-muted-foreground">
                    Action
                  </th>
                </tr>
              </thead>

              <tbody>
                {diseases.map((disease, i) => (
                  <tr
                    key={disease.id}
                    className={`transition-colors hover:bg-muted/40 ${
                      i % 2 === 0 ? "bg-transparent" : "bg-muted/10"
                    }`}
                  >
                    <td className="px-4 py-3 text-sm">{disease.name}</td>
                    <td className="px-4 py-3 text-sm">
                      {disease.category || "—"}
                    </td>
                    <td className="px-4 py-3 text-sm">
                      <span
                        className={`px-2 py-1 rounded-full text-xs font-medium ${
                          disease.isVisible
                            ? "bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300"
                            : "bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300"
                        }`}
                      >
                        {disease.isVisible ? "Visible" : "Hidden"}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <Button
                        onClick={() => navigate(`/admin/diseases/${disease.id}`)}
                        className="rounded-lg"
                      >
                        Edit Prompt
                      </Button>

                      {user?.identifier === ADMIN_EMAIL && (
                        <Button
                          variant="outline"
                          className="rounded-lg ml-3 hover:bg-red-400"
                          onClick={() =>
                            handleToggleVisibility(disease.id, disease.isVisible)
                          }
                        >
                          {disease.isVisible ? "Hide" : "Show"}
                        </Button>
                      )}

                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
