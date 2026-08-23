import { useAuth } from "./context/AuthContext";
import { LoginPage } from "./components/LoginPage";
import { ChatApp } from "./components/ChatApp";

export default function App() {
  const { user, ready } = useAuth();

  if (!ready) {
    return (
      <div className="flex h-full items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-slate-700 border-t-cyan-400" />
      </div>
    );
  }

  return user ? <ChatApp /> : <LoginPage />;
}
