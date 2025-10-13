import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { diseases, Disease } from "@/data/diseases";
import { Search, LogOut } from "lucide-react";

const Dashboard = () => {
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState<string>("All");
  const navigate = useNavigate();

  const categories = ["All", "Chronic", "Infectious", "Mental Health", "Autoimmune", "Cancer"];

  const filteredDiseases = diseases.filter((disease) => {
    const matchesSearch = disease.name.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesCategory = selectedCategory === "All" || disease.category === selectedCategory;
    return matchesSearch && matchesCategory;
  });

  const handleLogout = () => {
    localStorage.removeItem("isAuthenticated");
    navigate("/auth");
  };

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
          {filteredDiseases.map((disease) => (
            <Card
              key={disease.id}
              className="hover:shadow-lg transition-all duration-300 hover:scale-105 cursor-pointer group"
              onClick={() => navigate(`/plans/${disease.id}`)}
            >
              <CardHeader>
                <div className="flex items-start justify-between">
                  <CardTitle className="text-xl group-hover:text-primary transition-colors">
                    {disease.name}
                  </CardTitle>
                  {disease.popular && (
                    <Badge variant="secondary" className="ml-2">
                      Popular
                    </Badge>
                  )}
                </div>
                <CardDescription>{disease.description}</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <Badge variant="outline">{disease.category}</Badge>
                    <div className="text-right">
                      <div className="text-sm text-muted-foreground">Starting at</div>
                      <div className="text-lg font-bold text-primary">
                        ${(disease.plans.find(p => p.duration === "Yearly")!.price / 12).toFixed(2)}/mo
                      </div>
                      <div className="text-xs text-muted-foreground">billed yearly</div>
                    </div>
                  </div>
                  <Button variant="ghost" size="sm" className="w-full group-hover:bg-primary group-hover:text-primary-foreground">
                    View Plans →
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>

        {filteredDiseases.length === 0 && (
          <div className="text-center py-12">
            <p className="text-muted-foreground text-lg">No diseases found matching your search.</p>
          </div>
        )}
      </main>
    </div>
  );
};

export default Dashboard;
