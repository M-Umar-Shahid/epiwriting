import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Search, LogOut } from "lucide-react";
import { useAuth } from "@chainlit/react-client";

interface PriceDetail {
  price: string;
  stripePriceId: string;
}

interface CurrencyPrice {
  usd?: PriceDetail;
  brl?: PriceDetail;
}

interface Plan {
  interval: string;
  intervalCount: number;
  price: CurrencyPrice;
}

interface Disease {
  id: string;
  name: string;
  description: string;
  category: string;
  plans: Plan[];
}

const Dashboard = () => {
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState<string>("All");
  const [diseases, setDiseases] = useState<Disease[]>([]);
  const [activePlans, setActivePlans] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const navigate = useNavigate();
  const { user, logout } = useAuth();

  const categories = [
    "All",
    "Chronic",
    "Infectious",
    "Mental Health",
    "Autoimmune",
    "Cancer",
  ];

  // ✅ Fetch all diseases
  useEffect(() => {
    const fetchDiseases = async () => {
      try {
        const response = await fetch("http://localhost:8001/api/v1/diseases");
        if (!response.ok) throw new Error("Failed to fetch diseases");
        const data = await response.json();
        setDiseases(data);
      } catch (err: any) {
        setError(err.message);
      }
    };
    fetchDiseases();
  }, []);

  // ✅ Fetch user’s active subscriptions
  useEffect(() => {
    const fetchSubscriptions = async () => {
      if (!user?.identifier) return;
      try {
        const response = await fetch(
          `http://localhost:8001/api/stripe/user-subscriptions?email=${user.identifier}`
        );
        if (!response.ok) throw new Error("Failed to fetch subscriptions");
        const data = await response.json();
        const activeIds = data.map((s: any) => s.diseaseId);
        setActivePlans(activeIds);
      } catch (err: any) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    };
    fetchSubscriptions();
  }, [user]);

  const handleLogout = () => {
    logout(true);
  };

  const filteredDiseases = diseases.filter((disease) => {
    const matchesSearch = disease.name
      .toLowerCase()
      .includes(searchQuery.toLowerCase());
    const matchesCategory =
      selectedCategory === "All" || disease.category === selectedCategory;
    return matchesSearch && matchesCategory;
  });

  if (loading)
    return (
      <div className="min-h-screen flex items-center justify-center">
        <p className="text-muted-foreground text-lg">Loading diseases...</p>
      </div>
    );

  if (error)
    return (
      <div className="min-h-screen flex items-center justify-center">
        <p className="text-destructive text-lg">Error: {error}</p>
      </div>
    );

  return (
    <div className="min-h-screen bg-gradient-to-br from-background via-primary/5 to-accent/5">
      <header className="border-b bg-card/50 backdrop-blur-sm sticky top-0 z-10">
        <div className="container mx-auto px-4 py-4 flex items-center justify-between">
          <h1 className="text-2xl font-bold text-primary">Epiwriting</h1>
          <Button variant="ghost" onClick={handleLogout} size="sm">
            <LogOut className="w-4 h-4 mr-2" />
            Logout
          </Button>
        </div>
      </header>

      <main className="container mx-auto px-4 py-8">
        <div className="mb-8 space-y-4">
          <div>
            <h2 className="text-3xl font-bold mb-2">Select Your Research Focus</h2>
            <p className="text-muted-foreground">
              Choose a disease area to access AI-powered insights from real-world health data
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
                variant={selectedCategory === category ? "default" : "outline"}
                className="cursor-pointer"
                onClick={() => setSelectedCategory(category)}
              >
                {category}
              </Badge>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filteredDiseases.map((disease) => {
            const monthlyPlan =
              disease.plans.find(
                (p) => p.interval === "month" && p.intervalCount === 1
              ) || disease.plans[0];

            const monthlyUSD = monthlyPlan?.price?.usd?.price
              ? parseFloat(monthlyPlan.price.usd.price)
              : 0;

            const isActive = activePlans.includes(disease.id);

            return (
              <Card
                key={disease.id}
                className={`group p-6 space-y-4 transition-all duration-300 hover:shadow-lg hover:scale-105 cursor-pointer`}
                onClick={() =>
                  isActive
                    ? navigate(`/chatbot/${disease.id}`)
                    : navigate(`/plans/${disease.id}`)
                }
              >
                <div className="flex items-start justify-between">
                  <h3 className="text-xl font-semibold group-hover:text-primary transition-colors">
                    {disease.name}
                  </h3>
                  {isActive && (
                    <Badge className="bg-green-500 text-white">Active Plan</Badge>
                  )}
                </div>

                <p className="text-sm text-muted-foreground">
                  {disease.description}
                </p>

                <div className="space-y-3 pt-2">
                  <div className="flex items-center justify-between">
                    <Badge variant="outline">{disease.category}</Badge>
                    <div className="text-right">
                      <div className="text-sm text-muted-foreground">Starting at</div>
                      <div className="text-lg font-bold text-primary">
                        ${monthlyUSD.toFixed(2)}/mo
                      </div>
                    </div>
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    className="w-full group-hover:bg-primary group-hover:text-primary-foreground"
                  >
                    {isActive ? "Open Chatbot →" : "View Plans →"}
                  </Button>
                </div>
              </Card>
            );
          })}
        </div>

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
