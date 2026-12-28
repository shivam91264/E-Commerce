import { createRouter, createWebHistory } from 'vue-router'
const HomeView = () => import('../views/Home.vue')
const ShopView = () => import('../views/ShopView.vue')
const ProductDetails = () => import('../views/ProductDetails.vue')
const CartView = () => import('../views/CartView.vue')
const CheckoutView = () => import('../views/CheckoutView.vue')
const OrderSuccessView = () => import('../views/OrderSuccessView.vue')
const NewArrivalsView = () => import('../views/NewArrivalsView.vue')
const AboutView = () => import('../views/AboutView.vue')
const LoginView = () => import('../views/LoginView.vue')
const RegisterView = () => import('../views/RegisterView.vue')
const ProfileView = () => import('../views/ProfileView.vue')
const OrdersView = () => import('../views/OrdersView.vue')
const WishlistView = () => import('../views/WishlistView.vue')
const AddressesView = () => import('../views/AddressesView.vue')
const ContactView = () => import('../views/ContactView.vue')
const AdminDashboard = () => import('../views/admin/AdminDashboard.vue')
const AdminProducts = () => import('../views/admin/AdminProducts.vue')
const AdminCategories = () => import('../views/admin/AdminCategories.vue')
const AdminOrders = () => import('../views/admin/AdminOrders.vue')
const AdminUsers = () => import('../views/admin/AdminUsers.vue')
const AdminMessages = () => import('../views/admin/AdminMessages.vue')
const AdminAnalytics = () => import('../views/admin/AdminAnalytics.vue')
const SearchResultsView = () => import('../views/SearchResultsView.vue')
const CategoryView = () => import('../views/CategoryView.vue')
const ProductComparisonView = () => import('../views/ProductComparisonView.vue')
const TermsView = () => import('../views/TermsView.vue')
const PrivacyView = () => import('../views/PrivacyView.vue')


const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/',
      name: 'home',
      component: HomeView,
    },
    {
      path: '/shop',
      name: 'shop',
      component: ShopView,
    },
    {
      path: '/product/:id',
      name: 'product',
      component: ProductDetails,
    },
    {
      path: '/cart',
      name: 'cart',
      component: CartView,
      meta: { requiresAuth: true },
    },
    {
      path: '/checkout',
      name: 'checkout',
      component: CheckoutView,
      meta: { requiresAuth: true },
    },
    {
      path: '/ordersuccess',
      name: 'ordersuccess',
      component: OrderSuccessView,
      meta: { requiresAuth: true },
    },
    {
      path: '/newarrivals',
      name: 'newarrivals',
      component: NewArrivalsView,
    },
    {
      path: '/about',
      name: 'about',
      component: AboutView,
    },
    {
      path: '/login',
      name: 'login',
      component: LoginView,
    },
    {
      path: '/register',
      name: 'register',
      component: RegisterView,
    },
    {
      path: '/profile',
      name: 'profile',
      component: ProfileView,
      meta: { requiresAuth: true },
    },
    {
      path: '/order',
      name: 'order',
      component: OrdersView,
      meta: { requiresAuth: true },
    },
    {
      path: '/wishlist',
      name: 'wishlist',
      component: WishlistView,
      meta: { requiresAuth: true },
    },
    {
      path: '/addresses',
      name: 'addresses',
      component: AddressesView,
      meta: { requiresAuth: true },
    },
    {
      path: '/contact',
      name: 'contact',
      component: ContactView,
    },
    {
      path: '/admin/dashboard',
      name: 'admindashboard',
      component: AdminDashboard,
      meta: { requiresAuth: true, requiresAdmin: true },
    },
    {
      path: '/admin/products',
      name: 'adminproducts',
      component: AdminProducts,
      meta: { requiresAuth: true, requiresAdmin: true },
    },
    {
      path: '/admin/orders',
      name: 'adminorders',
      component: AdminOrders,
      meta: { requiresAuth: true, requiresAdmin: true },
    },
    {
      path: '/admin/categories',
      name: 'admincategories',
      component: AdminCategories,
      meta: { requiresAuth: true, requiresAdmin: true },
    },
    {
      path: '/admin/users',
      name: 'adminusers',
      component: AdminUsers,
      meta: { requiresAuth: true, requiresAdmin: true },
    },
    {
      path: '/admin/messages',
      name: 'adminmessages',
      component: AdminMessages,
      meta: { requiresAuth: true, requiresAdmin: true },
    },
    {
      path: '/admin/analytics',
      name: 'adminanalytics',
      component: AdminAnalytics,
      meta: { requiresAuth: true, requiresAdmin: true },
    },
    {
      path: '/searchresults',
      name: 'searchresults',
      component: SearchResultsView,
    },
    {
      path: '/categoryview',
      name: 'categoryview',
      component: CategoryView,
    },
    {
      path: '/productcomparisonview',
      name: 'productcomparisonview',
      component: ProductComparisonView,
    },
    {
      path: '/termsview',
      name: 'termsview',
      component: TermsView,
    },
    {
      path: '/privacyview',
      name: 'privacyview',
      component: PrivacyView,
    },
    
  ],
})

export default router

router.beforeEach((to) => {
  const token = localStorage.getItem('access_token')
  const isAdmin = localStorage.getItem('is_admin') === 'true'

  if (to.meta.requiresAuth && !token) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.meta.requiresAdmin && !isAdmin) {
    return { name: 'home' }
  }
  if (token && ['login', 'register'].includes(to.name)) {
    return { name: isAdmin ? 'admindashboard' : 'home' }
  }
  return true
})
