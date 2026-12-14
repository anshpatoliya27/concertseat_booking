import { BrowserRouter, Route, Routes } from "react-router-dom";
import Navbar from "./components/Navbar";
import { SessionProvider } from "./context/SessionContext";
import BookingConfirmationPage from "./pages/BookingConfirmationPage";
import CheckoutPage from "./pages/CheckoutPage";
import ConcertDetailPage from "./pages/ConcertDetailPage";
import ConcertListPage from "./pages/ConcertListPage";
import MyBookingsPage from "./pages/MyBookingsPage";

export default function App() {
  return (
    <SessionProvider>
      <BrowserRouter>
        <Navbar />
        <main>
          <Routes>
            <Route path="/" element={<ConcertListPage />} />
            <Route path="/concerts/:id" element={<ConcertDetailPage />} />
            <Route path="/checkout/:bookingId" element={<CheckoutPage />} />
            <Route path="/bookings/:bookingId/confirmation" element={<BookingConfirmationPage />} />
            <Route path="/bookings" element={<MyBookingsPage />} />
          </Routes>
        </main>
      </BrowserRouter>
    </SessionProvider>
  );
}
